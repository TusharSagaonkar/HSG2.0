import django.db.models.deletion
import vendors.models
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ("housing", "0012_member_addresses"),
        ("societies", "0010_remove_societycookinggasaccount_unique_society_cooking_gas_consumer_and_more"),
    ]
    operations = [
        migrations.CreateModel(
            name="Vendor",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=200)),
                ("legal_name", models.CharField(blank=True, max_length=250)),
                ("gstin", models.CharField(blank=True, max_length=15, validators=[vendors.models.validate_gstin])),
                ("trade_name", models.CharField(blank=True, max_length=250)),
                ("registration_date", models.DateField(blank=True, null=True)),
                ("constitution", models.CharField(blank=True, max_length=100)),
                ("gst_status", models.CharField(blank=True, max_length=50)),
                ("principal_place", models.TextField(blank=True)),
                ("state_jurisdiction", models.CharField(blank=True, max_length=200)),
                ("central_jurisdiction", models.CharField(blank=True, max_length=200)),
                ("nature_of_business", models.TextField(blank=True)),
                ("cancellation_date", models.DateField(blank=True, null=True)),
                ("contact_person", models.CharField(blank=True, max_length=200)),
                ("phone", models.CharField(blank=True, max_length=30)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("notes", models.TextField(blank=True)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("society", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="vendors", to="housing.society")),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.AddConstraint(
            model_name="vendor",
            constraint=models.UniqueConstraint(condition=~models.Q(gstin=""), fields=("society", "gstin"), name="vendor_unique_gstin_per_society"),
        ),
    ]
