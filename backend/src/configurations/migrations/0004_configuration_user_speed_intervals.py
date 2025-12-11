from django.db import migrations, models
import django.db.models.deletion

import configurations.models


class Migration(migrations.Migration):

    dependencies = [
        ('configurations', '0003_auto_20181005_0807'),
    ]

    operations = [
        migrations.CreateModel(
            name='ConfigurationSpeedInterval',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=30, verbose_name='Name')),
                ('start', models.PositiveSmallIntegerField(verbose_name='Interval from')),
                ('end', models.PositiveSmallIntegerField(verbose_name='Interval to')),
                ('order', models.PositiveSmallIntegerField(default=configurations.models.order_for_speed_intervals)),
                ('configuration', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='speed_intervals', to='configurations.Configuration', verbose_name='Configuration')),
            ],
            options={
                'verbose_name': 'Speed interval for Configuration',
                'verbose_name_plural': 'Speed intervals for Configuration',
                'ordering': ('order',),
            },
        ),
    ]
