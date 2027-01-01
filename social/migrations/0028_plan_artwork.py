from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("social", "0027_duet_opt_in")]
    operations = [
        migrations.AddField(
            model_name="coupleplanmodel", name="artwork",
            field=models.CharField(blank=True, default="", max_length=12),
        ),
    ]
