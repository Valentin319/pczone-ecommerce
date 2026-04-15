from django.contrib import admin
from .models import Banner, TopProduct, Category, Product, MemoryType, Socket

@admin.register(MemoryType)
class MemoryTypeAdmin(admin.ModelAdmin):
    pass

@admin.register(Socket)
class SocketAdmin(admin.ModelAdmin):
    pass

@admin.register(Banner)
class BannerAdmin(admin.ModelAdmin):
    list_display = ('title', 'is_active', 'order')
    list_editable = ('is_active', 'order')
    ordering = ('order',)

@admin.register(TopProduct)
class TopProductAdmin(admin.ModelAdmin):
    list_display  = ('product', 'position', 'is_active')
    list_editable = ('position', 'is_active')
    list_filter   = ('is_active',)
    ordering      = ('position',)

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display        = ('name', 'slug', 'is_active')
    prepopulated_fields = {'slug': ('name',)}

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'brand',
        'price',
        'cpu_socket',
        'chipset',
        'peripheral_type',
        'is_available',
        'category',
    )
    list_filter = (
        'is_available',
        'category',
        'brand',
        'memory_types',
        'cpu_socket',
        'peripheral_type',
    )
    list_editable = (
        'price',
        'is_available',
    )
    search_fields = ('name', 'brand')
    prepopulated_fields = {'slug': ('name',)}
    filter_horizontal = (
        'memory_types',
        'cooler_sockets',
    )

    fieldsets = (
        (None, {
            'fields': (
                'name',
                'slug',
                'description',
                'image',
                'brand',
                'price',
                'is_available',
                'category',
                'peripheral_type',
            )
        }),
        ('Socket & Chipset', {
            'fields': ('cpu_socket', 'chipset'),
            'classes': ('collapse',),
        }),
        ('Охладител', {
            'fields': (
                'cooler_sockets',
                'tdp',
            ),
            'classes': ('collapse',),
        }),
        ('Памет', {
            'fields': (
                'memory_types',
                'memory_slots',
                'max_memory',
            ),
            'classes': ('collapse',),
        }),
    )
