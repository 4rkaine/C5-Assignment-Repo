from django.apps import AppConfig
from django.conf import settings
from django.core import checks


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        @checks.register(checks.Tags.security)
        def fixed_otp_check(app_configs, **kwargs):
            if settings.OTP_FIXED_CODE and not settings.DEBUG:
                return [checks.Warning("OTP_FIXED_CODE is set: every login code is fixed and nothing is emailed.",
                                       hint="Unset OTP_FIXED_CODE once email delivery exists.", id="accounts.W001")]
            return []
