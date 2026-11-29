# Resolve a colisão entre ltv.Marketplace.user e integrations.MarketplaceRecord.user.
# A alteração é apenas no nome reverso; a coluna, os dados e as FKs permanecem os mesmos.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("ltv", "0002_seed_existing_users"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="marketplace",
            name="user",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="ltv_marketplace_records",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
