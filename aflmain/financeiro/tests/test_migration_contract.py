from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db.migrations.loader import MigrationLoader
from django.test import SimpleTestCase

from financeiro.models import Expense, RecurringExpense


class FinanceiroMigrationStateContractTests(SimpleTestCase):
    def test_expense_minimum_validators_match_the_latest_migration_state(self):
        migration_state = MigrationLoader(None).project_state()

        for model in (Expense, RecurringExpense):
            with self.subTest(model=model.__name__):
                key = (model._meta.app_label, model._meta.model_name)
                historical_field = migration_state.models[key].fields["amount"]
                current_field = model._meta.get_field("amount")

                historical_validator = next(
                    validator for validator in historical_field.validators
                    if isinstance(validator, MinValueValidator)
                )
                current_validator = next(
                    validator for validator in current_field.validators
                    if isinstance(validator, MinValueValidator)
                )

                self.assertIsInstance(current_validator.limit_value, Decimal)
                self.assertEqual(
                    current_validator.limit_value,
                    historical_validator.limit_value,
                )
