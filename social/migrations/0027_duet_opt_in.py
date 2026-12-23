from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('social', '0026_public_couple_follows')]
    operations = [
        migrations.CreateModel(name='DuetOptIn', fields=[
            ('member', models.OneToOneField(on_delete=models.CASCADE, primary_key=True, serialize=False,
                                            to='social.couplemembershipmodel')),
            ('partner_id', models.PositiveBigIntegerField()),
        ]),
    ]
