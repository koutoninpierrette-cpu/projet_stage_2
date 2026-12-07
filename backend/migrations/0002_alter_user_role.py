from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("backend", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(
                choices=[
                    ("CLIENT", "Client"),
                    ("AGENT", "Agent de support"),
                    ("SUPERVISOR", "Superviseur"),
                    ("ADMIN", "Administrateur"),
                ],
                default="CLIENT",
                max_length=20,
            ),
        ),
    ]