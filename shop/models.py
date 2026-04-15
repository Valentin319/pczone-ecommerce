from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from decimal import Decimal
import uuid
from django.urls import reverse
from uuid import uuid4
from datetime import datetime


# Create your models here.
class MemoryType(models.Model):
    """Тип памет: DDR4 или DDR5"""
    name = models.CharField(max_length=4, unique=True)

    def __str__(self):
        return self.name


class Category(models.Model):
    # Категории на продуктите (напр. Монитори, Процесори и т.н.)
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    icon = models.ImageField(upload_to='category_icons/', blank=True, null=True)    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ['name']

    def __str__(self):
        return self.name


class Socket(models.Model):
    """Сокет за процесор/дънна платка/охладител"""
    name = models.CharField(
        max_length=32,
        unique=True,
        verbose_name="Име на сокета",
        help_text="Например: LGA1700, AM5 и т.н."
    )

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_available = models.BooleanField(default=True)
    brand = models.CharField(max_length=100, default='Unknown')
    image = models.ImageField(upload_to='product_images/', blank=True, null=True)

    PERIPHERAL_CHOICES = [
        ('monitor', 'Монитор'),
        ('keyboard', 'Клавиатура'),
        ('mouse', 'Мишка'),
        ('headset', 'Слушалки'),
    ]
    peripheral_type = models.CharField(
        max_length=20,
        choices=PERIPHERAL_CHOICES,
        blank=True,
        null=True,
        verbose_name="Тип периферия",
        help_text="Изберете тип периферия (само ако категория = Периферия)"
    )

    # Заместване на старото поле `socket` с ForeignKey към новия модел:
    cpu_socket = models.ForeignKey(
        Socket,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Сокет (за CPU)",
        help_text="Изберете сокет за процесори/дънни платки"
    )

    # Добавяне на M2M връзка за охладители:
    cooler_sockets = models.ManyToManyField(
        Socket,
        blank=True,
        verbose_name="Поддържани сокети (за охладители)",
        help_text="Изберете всички сокети, които охладителят поддържа",
        related_name="cooler_products"
    )

    # Добавяне на TDP поле (за CPU и охладители):
    tdp = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="TDP (W)",
        help_text="Топлинна мощност (за CPU - консумация, за охладители - капацитет)"
    )

    chipset = models.CharField(
        max_length=16,
        blank=True,
        null=True,
        verbose_name="Chipset",
        help_text="B550, Z690 и т.н. (само за дънни платки)"
    )
    # За RAM модули:
    memory_types = models.ManyToManyField(
        MemoryType,
        blank=True,
        verbose_name="Поддържани типове памет",
        help_text="Избери DDR4 и/или DDR5 (само за RAM и дънни платки)"
    )

    # За дънни платки: брой слотове и максимален капацитет
    memory_slots = models.PositiveIntegerField(
        blank=True, null=True,
        verbose_name="Брой слотове памет",
        help_text="Напр. 4 (само за дънни платки)"
    )
    max_memory = models.PositiveIntegerField(
        blank=True, null=True,
        verbose_name="Макс. памет (GB)",
        help_text="Напр. 128 (само за дънни платки)"
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name='products'
    )
    is_promotion = models.BooleanField(default=False, verbose_name="Промоция")
    original_price = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        blank=True, 
        null=True,
        verbose_name="Оригинална цена"
    )
    discount_percent = models.PositiveIntegerField(
        default=0,
        verbose_name="Процент отстъпка",
        help_text="Процент отстъпка (напр. 10 за 10%)"
    )

    def save(self, *args, **kwargs):
        # Активиране на промоция
        if self.discount_percent > 0 and not self.is_promotion:
            self.original_price = self.price  # Запазва оригиналната цена
            self.price = self.price * (1 - self.discount_percent/100)  # Нова цена
            self.is_promotion = True
        
        # Деактивиране на промоция
        elif self.discount_percent == 0 and self.is_promotion:
            if self.original_price:
                self.price = self.original_price  # Връща оригиналната цена
            self.original_price = None
            self.is_promotion = False
            
        super().save(*args, **kwargs)

    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class Banner(models.Model):
    title = models.CharField(max_length=100, blank=True)
    image = models.ImageField(upload_to='banners/')
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.title or f"Банер #{self.pk}"


class TopProduct(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        limit_choices_to={'is_available': True},  # Само активни продукти
        verbose_name="Базов продукт"
    )
    # Допълнителни полета, които НЯМА в Product
    position = models.PositiveIntegerField(
        default=0,
        verbose_name="Позиция в лентата"
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Активен в топ продукти"
    )

    class Meta:
        ordering = ['position']  # Автоматично сортиране
        verbose_name = "Топ продукт"
        verbose_name_plural = "Топ продукти"
        permissions = [
            ("manage_topproduct", "Може да управлява топ продуктите")  # Само за админи
        ]

    def __str__(self):
        return f"{self.product.name} (Топ: {self.position})"

class Cart(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        verbose_name="Потребител"
    )
    session_key = models.CharField(
        max_length=40,
        null=True,
        blank=True,
        verbose_name="Ключ на сесията"
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата на създаване"
    )

    class Meta:
        verbose_name = "Количка"
        verbose_name_plural = "Колички"
        unique_together = ['user', 'session_key']  # Важно! Забранява дублиране
        indexes = [
            models.Index(fields=['user', 'session_key']),  # Подобрена производителност
        ]
        ordering = ['-created_at']

    def __str__(self):
        if self.user:
            return f"Количка на {self.user.username} (ID: {self.pk})"
        return f"Количка за гост (Сесия: {self.session_key})"

    assembly_required = models.BooleanField(default=False)

    @property
    def total_price(self):
        total = sum(item.subtotal for item in self.items.all())
        if self.assembly_required:
            total += 100  # или взимаш стойността от константа/setting
        return total
    
    @property
    def total_items(self):
        """Брой продукти в количката"""
        return self.items.count()


class CartItem(models.Model):
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name='items',  # Важно за обратни заявки: cart.items.all()
        verbose_name="Количка"
    )
    product = models.ForeignKey(
        'Product',
        on_delete=models.CASCADE,
        related_name='cart_items',
        verbose_name="Продукт"
    )
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        verbose_name="Количество"
    )
    added_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата на добавяне"
    )

    class Meta:
        verbose_name = "Артикул в количка"
        verbose_name_plural = "Артикули в колички"
        unique_together = ['cart', 'product']  # Забранява дублиране на продукт
        indexes = [
            models.Index(fields=['cart', 'product']),  # Оптимизация за търсене
        ]

    def __str__(self):
        return f"{self.quantity} x {self.product.name} (Количка #{self.cart.pk})"

    @property
    def subtotal(self):
        """Изчислява междинна сума за артикула"""
        return self.product.price * self.quantity


class Order(models.Model):
    """Поръчка с възможност за COD и Card (Stripe) плащане"""

    ORDER_STATUS_CHOICES = [
        ('pending',    'Pending Payment'),
        ('paid',       'Paid'),
        ('processing', 'Processing'),
        ('shipped',    'Shipped'),
        ('delivered',  'Delivered'),
        ('cancelled',  'Cancelled'),
        ('refunded',   'Refunded'),
        ('on_hold',    'On Hold'),
    ]

    PAYMENT_METHOD_CHOICES = [
        ('cod',  'Наложен платеж'),
        ('card', 'Плащане с карта'),
    ]

    SHIPPING_METHODS = [
        ('standard', 'Standard Shipping'),
        ('express',  'Express Shipping'),
        ('pickup',   'Store Pickup'),
    ]

    # ========== Полета ==========
    user           = models.ForeignKey(User, on_delete=models.PROTECT, related_name='orders')
    order_number   = models.CharField(max_length=50, unique=True, db_index=True)

    email          = models.EmailField()
    phone          = models.CharField(max_length=30)

    subtotal       = models.DecimalField(max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))])
    tax_amount     = models.DecimalField(max_digits=10, decimal_places=2, default=0,
        validators=[MinValueValidator(Decimal('0.00'))])
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0,
        validators=[MinValueValidator(Decimal('0.00'))])
    shipping_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0,
        validators=[MinValueValidator(Decimal('0.00'))])
    total_amount   = models.DecimalField(max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))])

    payment_method = models.CharField(max_length=10,
        choices=PAYMENT_METHOD_CHOICES,
        default='cod',
        verbose_name="Метод на плащане")
    status         = models.CharField(max_length=20,
        choices=ORDER_STATUS_CHOICES,
        default='pending',
        db_index=True)

    shipping_method  = models.CharField(max_length=20,
                                        choices=SHIPPING_METHODS,
                                        default='standard')
    tracking_number = models.CharField(max_length=100, blank=True, null=True)

    paid_at       = models.DateTimeField(null=True, blank=True, verbose_name="Дата на плащане")
    shipped_at    = models.DateTimeField(null=True, blank=True)

    shipping_name     = models.CharField(max_length=200)
    shipping_company  = models.CharField(max_length=200, blank=True, null=True)
    shipping_address  = models.TextField()
    shipping_address2 = models.TextField(blank=True, null=True)
    shipping_city     = models.CharField(max_length=100)
    shipping_state    = models.CharField(max_length=100, blank=True, null=True)
    shipping_postal_code = models.CharField(max_length=20)
    shipping_country  = models.CharField(max_length=100)

    customer_notes = models.TextField(blank=True, null=True)
    admin_notes    = models.TextField(blank=True, null=True)

    created_at     = models.DateTimeField(auto_now_add=True)
    updated_at     = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['order_number']),
            models.Index(fields=['user', 'created_at']),
        ]

    # ========== Логика ==========
    def save(self, *args, **kwargs):
        # Ако платите с карта и зададете статус 'paid', сетваме paid_at
        if self.payment_method == 'card' and self.status == 'paid' and not self.paid_at:
            self.paid_at = timezone.now()
        # Преизчисляване на total_amount преди запис
        self.total_amount = self.calculate_total()
        if not self.order_number:
            self.order_number = self.generate_order_number()
        super().save(*args, **kwargs)

    @classmethod
    def generate_order_number(cls):
        return datetime.now().strftime('%Y%m%d') + str(uuid4())[:8]

    def calculate_total(self):
        return (
            Decimal(self.subtotal) +
            Decimal(self.tax_amount) +
            Decimal(self.shipping_amount) -
            Decimal(self.discount_amount)
        )

    def get_absolute_url(self):
        return reverse('order_detail', kwargs={'order_number': self.order_number})

    def __str__(self):
        return (
            f"Order {self.order_number} - "
            f"{self.total_amount:.2f} лв. ({self.get_payment_method_display()})"
        )

class OrderItem(models.Model):
    """Подробен модел за артикули в поръчка"""
    
    order = models.ForeignKey(
        Order, 
        on_delete=models.CASCADE, 
        related_name='items'
    )
    product = models.ForeignKey(
        Product,  # Ако имате Product модел
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )
    
    # Информация за продукта
    product_name = models.CharField(max_length=200)
    product_sku = models.CharField(max_length=100, blank=True, null=True)
    product_description = models.TextField(blank=True, null=True)
    
    # Количествени и ценови данни
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(
        max_digits=10, 
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))]
    )
    discount_per_unit = models.DecimalField(
        max_digits=10, 
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    total_price = models.DecimalField(
        max_digits=10, 
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))]
    )
    
    # Допълнителни атрибути
    attributes = models.JSONField(
        blank=True, 
        null=True,
        help_text="Допълнителни характеристики на продукта"
    )
    
    class Meta:
        verbose_name = 'Order Item'
        verbose_name_plural = 'Order Items'
        ordering = ['id']
    
    def __str__(self):
        return f"{self.product_name} x {self.quantity} (Order: {self.order.order_number})"
    
    def save(self, *args, **kwargs):
        self.total_price = (Decimal(self.unit_price) - Decimal(self.discount_per_unit)) * self.quantity
        super().save(*args, **kwargs)
    
    def get_absolute_url(self):
        if self.product:
            return self.product.get_absolute_url()
        return None

