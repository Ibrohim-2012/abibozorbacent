# Alohida fayl: DRF buni o'zi yuklanayotganda import qiladi, rest_framework.views bilan birga tursa aylanib qoladi
from rest_framework.authentication import SessionAuthentication


class SessionAuth(SessionAuthentication):
    def authenticate_header(self, request):
        # Shu bo'lmasa DRF kirmagan foydalanuvchiga 401 emas, 403 qaytaradi
        return "Session"
