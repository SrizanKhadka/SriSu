from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APITestCase

from social.models import PersonalPage, SharedPage
from social.services.relationship_service import end_connection
from social.test_couple_profile import ProfileFixtures


class LivingTests(ProfileFixtures, APITestCase):
    url = "/api/social/profiles/living/"

    def get(self, user):
        self.client.force_authenticate(user)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r["Cache-Control"], "private, no-store")
        return r.data["data"]

    def edit(self, who, action, code=200, prior=None, **values):
        state = prior or self.get(who)
        self.client.force_authenticate(who)
        body = {k: state[k] for k in ("audience", "revision", "round_id")}
        r = self.client.patch(self.url, dict(body, action=action, values=values), format="json")
        self.assertEqual(r.status_code, code, r.data)
        return r.data.get("data")

    def test_permissions_and_lifetime(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(self.url).status_code, (401, 403))
        self.edit(self.viewer, "detail", key="joy", text="Private", share=False)
        self.edit(self.viewer, "detail", 409, key="joy", text="Private", share=True)
        self.edit(self.first, "detail", key="usual", text="Tea", share=False)
        self.edit(self.first, "detail", key="joy", text="Cats", share=True)
        self.edit(self.first, "note", text="Tomorrow", duration="tonight")
        partner = self.get(self.second)["partner"]
        self.assertEqual(list(partner["details"]), ["joy"])
        self.assertEqual(partner["note"], "Tomorrow")
        self.assertNotIn("partner", self.get(self.viewer))
        PersonalPage.objects.filter(user=self.first).update(expires=timezone.now()-timedelta(seconds=1))
        self.assertNotIn("note", self.get(self.second)["partner"])
        self.edit(self.viewer, "letter", 409, prior=self.get(self.first), text="x")
        self.publish(["identity"])
        self.client.force_authenticate(self.viewer)
        self.assertNotIn("Cats", str(self.client.get(self.base).data))
        before = self.get(self.first)
        end_connection(connection_id=self.target.couple_connection_id, actor=self.first)
        self.edit(self.first, "letter", 409, prior=before, text="x")
        self.assertNotIn("partner", self.get(self.second))

    def test_phrases_and_letters(self):
        args = dict(title="One more", meaning="Stay", origin="Sunday", art=1)
        prior = self.get(self.first)
        phrase = self.edit(self.first, "phrase", **args)["phrases"][0]
        self.edit(self.first, "phrase", 409, prior=prior, **args)
        self.edit(self.second, "remove", 409, id=phrase["id"])
        self.edit(self.first, "remove", id=phrase["id"])
        self.edit(self.first, "letter", text="Thanks")
        letter = self.get(self.second)["received"]
        self.edit(self.second, "hide", id=letter["id"])
        self.assertNotIn("received", self.get(self.second))
        self.assertEqual(self.get(self.first)["sent"], "Thanks")
        self.edit(self.first, "letter", text="Another")
        self.edit(self.second, "hide", 409, id=letter["id"])

    def test_sealing_and_reset(self):
        stale = self.get(self.second)
        self.edit(self.first, "seal", 400, picks=["bus", "bus"])
        self.edit(self.first, "seal", 400, picks=["unknown"])
        self.edit(self.first, "seal", picks=["pottery", "bus"])
        self.assertNotIn("pottery", str(self.get(self.second)))
        self.edit(self.first, "seal", 409, picks=["momos"])
        result = self.edit(self.second, "seal", prior=stale, picks=["pottery", "sunrise"])
        self.assertEqual(result["matches"], ["pottery"])
        self.assertNotIn("bus", str(result))
        self.assertFalse(SharedPage.objects.get().ballots)
        self.edit(self.first, "withdraw", 409)
        self.edit(self.first, "restart")
        self.edit(self.second, "seal", 409, prior=result, picks=["bus"])
        self.edit(self.second, "seal", picks=["momos"])
        self.edit(self.second, "withdraw")
        self.edit(self.second, "seal", picks=["sunrise"])
        self.assertTrue(self.edit(self.first, "seal", picks=["bus"])["resolved"])
        self.assertEqual(self.get(self.second)["matches"], [])

    def test_private_album_and_malformed_commands(self):
        photo = self.first.user_photos.create(photo=SimpleUploadedFile("fixture.jpg", b"synthetic fixture"))
        self.addCleanup(photo.photo.delete, save=False)
        url = self.get(self.first)["album"][0].removeprefix("http://testserver")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        response.close()
        for outsider in [self.second, self.viewer]:
            self.assertNotIn(url, self.get(outsider)["album"])
            self.assertEqual(self.client.get(url).status_code, 404)
        photo.removed = True
        photo.save()
        self.assertEqual(self.get(self.first)["album"], [])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.edit(self.first, "note", 400, text="x" * 126, duration="week")
        self.edit(self.first, "letter", 400, text="x", recipient=self.viewer.pk)
        self.edit(self.first, "phrase", 400, title=" ", meaning="y", origin="z", art=2)
        self.edit(self.first, "seal", 400, picks=["momos", "bus", "sunrise"])

    def test_unlink_strips_grants_and_shared_contents(self):
        self.edit(self.first, "detail", key="usual", text="Tea", share=True)
        self.edit(self.second, "letter", text="Thank you")
        self.edit(self.first, "note", text="Soon", duration="today")
        self.edit(self.first, "phrase", title="T", meaning="M", origin="O", art=0)
        self.edit(self.first, "seal", picks=["bus"])
        end_connection(connection_id=self.target.couple_connection_id, actor=self.second)
        owner = self.get(self.first)
        self.assertFalse(owner["me"]["details"]["usual"]["shared"])
        for field in ("note", "phrases", "received", "sealed", "partner", "room"):
            self.assertNotIn(field, owner)
        self.assertNotIn("note", owner["me"])
        self.edit(self.first, "seal", 409, picks=["pottery"])
