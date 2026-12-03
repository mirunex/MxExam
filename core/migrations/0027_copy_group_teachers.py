from django.db import migrations


def copy_teachers(apps, schema_editor):
    Group = apps.get_model('core', 'Group')

    for group in Group.objects.exclude(teacher__isnull=True).iterator():
        group.teachers.add(group.teacher_id)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0026_group_teachers_alter_group_teacher'),
    ]

    operations = [
        migrations.RunPython(
            copy_teachers,
            migrations.RunPython.noop,
        ),
    ]


