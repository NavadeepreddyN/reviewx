from django.contrib import admin
from .models import Organization, OrganizationInvitation, OrganizationMember

admin.site.register(Organization)
admin.site.register(OrganizationMember)
admin.site.register(OrganizationInvitation)
