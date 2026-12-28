import uuid
from django.conf import settings
from django.db import models
from django.utils.text import slugify


class CustomRule(models.Model):
    TYPE_REGEX = "regex"
    TYPE_FORBIDDEN_IMPORT = "forbidden_import"
    TYPE_THRESHOLD = "threshold"
    RULE_TYPE_CHOICES = [
        (TYPE_REGEX, "Regex Pattern"),
        (TYPE_FORBIDDEN_IMPORT, "Forbidden Import"),
        (TYPE_THRESHOLD, "Quality Threshold"),
    ]

    SEVERITY_CHOICES = [
        ("critical", "Critical"),
        ("high", "High"),
        ("medium", "Medium"),
        ("low", "Low"),
        ("info", "Info"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="custom_rules",
    )
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120)
    description = models.TextField(blank=True, default="")
    rule_type = models.CharField(max_length=24, choices=RULE_TYPE_CHOICES, default=TYPE_REGEX)
    language = models.CharField(max_length=40, default="any")  # any | python | javascript
    pattern = models.CharField(max_length=300, blank=True, default="")
    threshold_value = models.FloatField(null=True, blank=True)
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, default="medium")
    is_enabled = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_custom_rules",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "custom_rules"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "slug"], name="uq_custom_rule_org_slug"),
        ]

    def __str__(self):
        return f"{self.name} ({self.organization.slug})"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:100] or "rule"
            candidate = base
            idx = 1
            while CustomRule.objects.filter(organization=self.organization, slug=candidate).exclude(pk=self.pk).exists():
                idx += 1
                candidate = f"{base}-{idx}"
            self.slug = candidate
        super().save(*args, **kwargs)
