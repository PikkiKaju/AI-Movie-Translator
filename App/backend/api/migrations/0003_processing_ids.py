from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("api", "0002_video_duration")]

    operations = [
        migrations.AddField(
            model_name="video",
            name="processing_media_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="subtitles",
            name="processing_job_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="subtitles",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("processing", "Processing"),
                    ("ready", "Ready"),
                    ("completed", "Completed"),
                    ("failed", "Failed"),
                ],
                default="pending",
                max_length=20,
            ),
        ),
    ]
