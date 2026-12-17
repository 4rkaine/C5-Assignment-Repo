from django.contrib import admin

from .models import Procedure, ReportTemplate, ReportTemplateVersion

admin.site.register(Procedure)
admin.site.register(ReportTemplate)
admin.site.register(ReportTemplateVersion)
