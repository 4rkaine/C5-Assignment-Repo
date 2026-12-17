from django.contrib import admin

from .models import Report, ReportVersion

admin.site.register(Report)
admin.site.register(ReportVersion)
