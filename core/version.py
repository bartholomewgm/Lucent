"""Версия Lucent: одна на программу (проверка обновлений) и на сборку (build.py, установщик)"""

APP_VERSION = "1.10.0"
GITHUB_REPO = "bartholomewgm/Lucent"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
# Куда отправлять отчёты об ошибках (sentry.io → проект → Client Keys). Пусто — не отправлять.
# Ключ публичный по замыслу Sentry: с ним можно только присылать события, читать — нельзя
SENTRY_DSN = "https://b58fea6409777b29aba7746fb82bda4f@o4512526542241792.ingest.de.sentry.io/4512526564065360"
# Discord Rich Presence: Application ID приложения «Lucent» из discord.com/developers. Пусто — выключено.
DISCORD_CLIENT_ID = "1578375455671713812"
