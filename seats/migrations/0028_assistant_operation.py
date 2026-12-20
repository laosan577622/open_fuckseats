import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('seats', '0027_readable_exam_snapshot_names')]
    operations = [
        migrations.CreateModel(
            name='AssistantOperation',
            fields=[
                ('id', models.UUIDField(primary_key=True, serialize=False, default=uuid.uuid4, editable=False)),
                ('batch', models.UUIDField(default=uuid.uuid4, db_index=True)),
                ('owner', models.CharField(max_length=80, db_index=True)),
                ('client', models.CharField(max_length=80)),
                ('kind', models.CharField(max_length=40)),
                ('rooms', models.JSONField(default=list)),
                ('state', models.CharField(max_length=20, db_index=True)),
                ('title', models.CharField(max_length=160)),
                ('progress', models.PositiveSmallIntegerField(default=0)),
                ('pinned', models.BooleanField(default=False)),
                ('revision', models.CharField(max_length=64, blank=True)),
                ('data', models.JSONField(default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True, db_index=True)),
            ],
        ),
    ]
