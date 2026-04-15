# shop/admin_seller.py

from django.contrib import admin
from django.contrib.admin import AdminSite
from django.utils.translation import gettext_lazy as _
from .models import Product

class SellerAdminSite(AdminSite):
    # Задаваме заглавията, които ще се виждат в горната част на страницата
    site_header = _("PCZone Seller Dashboard")
    site_title  = _("Seller Dashboard")
    index_title = _("Управление само на продукти")

    def has_permission(self, request):
        """
        Тази функция позволява достъп до панела само на:
        1) Суперюзъри (is_superuser),
        2) или активни потребители (is_active), които са member на групата 'sellers'.
        """
        user = request.user

        return (
            user.is_active
            and user.is_authenticated
            and user.groups.filter(name='sellers').exists()
        )

# Създаваме една инстанция на нашия CustomAdminSite
seller_admin_site = SellerAdminSite(name='seller_admin')

# Регистрираме единствено модела Product
class ProductAdmin(admin.ModelAdmin):
    list_display   = ('name', 'brand', 'price', 'category', 'is_available')
    list_filter    = ('category', 'brand', 'is_available')
    search_fields  = ('name', 'brand', 'description')
    # (Добавете още настройки, ако желаете: ordering, list_per_page и т.н.)

seller_admin_site.register(Product, ProductAdmin)
