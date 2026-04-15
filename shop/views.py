from .forms import UserRegistrationForm
from django.contrib import messages
from django.contrib.auth.models import Group
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from .models import Product, Cart, CartItem, Category, Banner, TopProduct
from django.db.models import Min, Max, F, Q
from django.http import JsonResponse
from django.views.decorators.http import require_POST
import json
from django.core.mail import send_mail
from django.http import JsonResponse, HttpResponseBadRequest
from django.db import IntegrityError
from django.utils.safestring import mark_safe
from django.conf import settings
from django.contrib.auth.views import PasswordResetView
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.urls import reverse
from decimal import Decimal, InvalidOperation
import stripe
from django.conf import settings
from .models import Order, OrderItem

stripe.api_key = settings.STRIPE_SECRET_KEY


class QuickPasswordResetView(PasswordResetView):
    # Използваме нашия минимален шаблон за формата
    template_name = 'shop/password_reset_form.html'
    # Текстът на имейла
    email_template_name = 'shop/password_reset_email.html'
    # След submit връщаме директно на login
    success_url = reverse_lazy('login')

    def form_valid(self, form):
        # Показваме обобщено съобщение
        messages.success(self.request,
            "Ако имате акаунт, ще получите линк за смяна на паролата по имейл.")
        return super().form_valid(form)
    
def register(request):
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()  # Запазваме потребителя и го хващаме в променлива
            user_group = Group.objects.get(name='User')  # Вземаме групата "User"
            user.groups.add(user_group)  # Добавяме потребителя към групата 

            messages.success(request, 'Регистрацията беше успешна! Влез в профила си.')
            return redirect('login')  # 'login' ще създадем в urls.py
    else:
        form = UserRegistrationForm()
    
    return render(request, 'shop/register.html', {'form': form})

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)

        if user:
            login(request, user)

            if user.is_superuser:
                return redirect('/admin/')
            elif user.groups.filter(name='Seller').exists():
                return redirect('/admin/')
            elif user.groups.filter(name='User').exists():
                return redirect('/')
            else:
                messages.warning(request, 'Нямате присвоена роля.')
                return redirect('login')
        else:
            messages.error(request, 'Грешно потребителско име или парола.')

    return render(request, 'shop/login.html')

def logout_view(request):
    logout(request)
    return redirect('/')  # След logout връща на home

def navbar_view(request):
    return render(request, 'shop/navbar.html')

def home_view(request):
    banners = Banner.objects.filter(is_active=True).order_by('order')
    top_products = (
        TopProduct.objects
                .filter(is_active=True)
                .select_related('product')
                .order_by('position')
    )
    return render(request, 'shop/home.html', {
        'banners':     banners,
        'top_products': top_products,
    })

def products_by_category(request, slug):
    # 1. Вземаме категорията
    category = get_object_or_404(Category, slug=slug, is_active=True)

    # 2. Всички активни продукти от нея
    products = (
        category.products
                .filter(is_available=True)
                .select_related('category')   # зареждаме едновременно и категорията
                .order_by('-created_at')
    )

    # 3. Уникални брандове за филтрите
    filter_brands = (
        products.values_list('brand', flat=True)
                .distinct()
                .order_by('brand')
    )

    # 4. Минимална и максимална цена
    price_data = products.aggregate(
        min_price=Min('price'),
        max_price=Max('price'),
    )

    # 5. Контекст за шаблона
    return render(request, 'shop/category.html', {
        'category': category,
        'products': products,
        'filter_brands': filter_brands,               # <- нов ключ вместо старото 'brands'
        'min_price': price_data['min_price'] or 0,     # <- за slider min
        'max_price': price_data['max_price'] or 0,     # <- за slider max
    })

@login_required(login_url='login')
def add_to_cart(request, product_id):
    # Проверяваме, че идва POST AJAX заявка
    if request.method != 'POST' or request.headers.get('x-requested-with') != 'XMLHttpRequest':
        return JsonResponse({'success': False, 'error': 'Невалидна заявка'}, status=400)

    product = get_object_or_404(
        Product.objects.select_related('category'),
        id=product_id,
        is_available=True
    )

    # Уверяваме се, че има session_key
    if not request.session.session_key:
        request.session.save()

    # Създаване/взимане на количка
    if request.user.is_authenticated:
        cart, created = Cart.objects.get_or_create(
            user=request.user,
            defaults={'session_key': None}
        )
    else:
        cart, created = Cart.objects.get_or_create(
            session_key=request.session.session_key,
            defaults={'user': None}
        )

    # Добавяне/увеличаване на артикул
    cart_item, item_created = CartItem.objects.get_or_create(
        cart=cart,
        product=product,
        defaults={'quantity': 1}
    )

    if not item_created:
        if cart_item.quantity < 30:
            cart_item.quantity = F('quantity') + 1
            cart_item.save(update_fields=['quantity'])
        else:
            return JsonResponse({'success': False, 'error': 'Достигнат е максималният брой продукти.'}, status=400)

    # Връщаме успех и новия брой артикули в количката
    return JsonResponse({
        'success': True,
        'cart_item_count': cart.items.count()
    })

def _get_cart(request):
    """Връща Cart инстанция за текущия потребител или сесия."""
    if request.user.is_authenticated:
        cart, _ = Cart.objects.get_or_create(user=request.user)
    else:
        if not request.session.session_key:
            request.session.save()
        cart, _ = Cart.objects.get_or_create(session_key=request.session.session_key)
    return cart

def cart_view(request):
    cart = _get_cart(request)
    items = cart.items.select_related('product')
    products_subtotal = sum(item.subtotal for item in items)
    
    # Проверка за пълна конфигурация
    required_slugs = {
        'kompyutrna-kutiya', 'procesorcpu', 'dnna-platka', 
        'pametram', 'video-kartagpu', 'zahranvane', 
        'tvrd-diskssd', 'ohladitel-za-procesor'
    }
    present_slugs = set(items.values_list('product__category__slug', flat=True))
    has_full_configuration = required_slugs.issubset(present_slugs)
    
    return render(request, 'shop/cart.html', {
        'cart': cart,
        'items': items,
        'products_subtotal': products_subtotal,
        'has_full_configuration': has_full_configuration,  # <- Добавено!
    })

def remove_from_cart(request, item_id):
    # Вземаме артикула и асоциираната количка
    item = get_object_or_404(CartItem, pk=item_id)
    cart = item.cart

    # Изтриваме артикула
    item.delete()

    # Проверка кои категории продукти остават
    present_slugs = set(
        cart.items
            .select_related('product__category')
            .values_list('product__category__slug', flat=True)
    )

    # Сет от категориите, които са задължителни за услугата сглобяване
    required = {
        'kompyutrna-kutiya',  # кутия
        'procesorcpu',        # процесор
        'dnna-platka',        # дънна платка
        'pametram',            # RAM (първи модул)
        'video-kartagpu',
        'zahranvane',
        'tvrd-diskssd',
        'ohladitel-za-procesor'
    }

    # Ако липсва поне една от тях, махаме флага
    if not required.issubset(present_slugs) and cart.assembly_required:
        cart.assembly_required = False
        cart.save(update_fields=['assembly_required'])

    return redirect('cart_view')

@require_POST
def update_cart_item(request, item_id):
    """
    Обработва POST JSON { "quantity": <int> } и връща:
    {
        success: True|False,
        new_quantity: int,
        subtotal: "12.34",
        cart_total: "123.45"
    }
    """
    try:
        payload = json.loads(request.body)
        new_qty = int(payload.get('quantity', 1))
        # ограничаваме количеството
        if new_qty < 1 or new_qty > 30:
            return JsonResponse({'success': False, 'error': 'Невалидно количество'}, status=400)

        # взимаме артикула и ъпдейтваме
        cart_item = get_object_or_404(CartItem, pk=item_id)
        cart_item.quantity = new_qty
        cart_item.save(update_fields=['quantity'])

        # преизчисляваме междинната сума и общата
        subtotal = cart_item.quantity * cart_item.product.price
        cart = cart_item.cart
        cart_total = sum(i.quantity * i.product.price for i in cart.items.all())

        return JsonResponse({
            'success': True,
            'new_quantity': cart_item.quantity,
            'subtotal': f'{subtotal:.2f}',
            'cart_total': f'{cart_total:.2f}',
        })
    except (ValueError, json.JSONDecodeError):
        return JsonResponse({'success': False, 'error': 'Неправилен JSON'}, status=400)

def configurator_view(request):
    # 1. Кутии и списък с марки за филтъра
    cases = Product.objects.filter(
        category__slug='kompyutrna-kutiya',
        is_available=True
    )

    # Добавяме order_by('brand') преди distinct()
    case_brands = (
        cases
            .order_by('brand')                # първо сортираме по brand
            .values_list('brand', flat=True)  # после взимаме само марките като list of strings
            .distinct()                       # и накрая премахваме дублирани
    )

    # 2. Останалите данни за CPU, MB, RAM и т.н.
    cpus = Product.objects.filter(category__slug='procesorcpu', is_available=True)
    coolers = Product.objects.filter(category__slug='ohladitel-za-procesor', is_available=True)
    motherboards = Product.objects.filter(category__slug='dnna-platka', is_available=True)
    rams = Product.objects.filter(category__slug='pametram', is_available=True)
    gpus = Product.objects.filter(category__slug='video-kartagpu', is_available=True)
    disks_ssd = Product.objects.filter(category__slug='tvrd-diskssd', is_available=True)
    psus = Product.objects.filter(category__slug='zahranvane', is_available=True)

    monitors = Product.objects.filter(
        category__slug="periferiya",
        peripheral_type="monitor",
        is_available=True
    ).order_by("price")

    keyboards = Product.objects.filter(
        category__slug="periferiya",
        peripheral_type="keyboard",
        is_available=True
    ).order_by("price")

    mice = Product.objects.filter(
        category__slug="periferiya",
        peripheral_type="mouse",
        is_available=True
    ).order_by("price")

    headsets = Product.objects.filter(
        category__slug="periferiya",
        peripheral_type="headset",
        is_available=True
    ).order_by("price")

    speakers = Product.objects.filter(
        category__slug="periferia",
        peripheral_type="speaker",
        is_available=True
    ).order_by("price")

    accessories = Product.objects.filter(
        category__slug='aksesuari', 
        is_available=True
    )

    context = {
        'cases': cases,
        'case_brands': case_brands,
        'cpus': cpus,
        'coolers': coolers,
        'motherboards': motherboards,
        'rams': rams,
        'gpus': gpus,
        'disks_ssd': disks_ssd,
        'psus': psus,
        'monitors': monitors,
        'keyboards': keyboards,
        'mice': mice,
        'headsets': headsets,
        'speakers': speakers,
        'accessories': accessories,
    }
    return render(request, 'shop/configurator.html', context)


def search_view(request):
    query = request.GET.get('q', '').strip()
    products = Product.objects.none()  # Празен QuerySet по подразбиране
    
    if query:
        try:
            products = Product.objects.filter(
                Q(name__icontains=query) |
                Q(brand__icontains=query) |
                Q(category__name__icontains=query),
                is_available=True
            ).select_related('category').distinct()
            
            if not products.exists():
                messages.info(request, f"Няма намерени продукти за '{query}'")
                
        except Exception as e:
            messages.error(request, "Възникна грешка при търсенето")
            # Можете да логнете грешката за администратора:
            # import logging
            # logger = logging.getLogger(__name__)
            # logger.error(f"Грешка при търсене: {str(e)}")
    
    return render(request, 'shop/search_results.html', {
        'products': products,
        'query': query,
    })

def product_request(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        email = request.POST.get('email')
        product = request.POST.get('searched_product')
        message = request.POST.get('message')
        
        # Изпращане на имейл
        subject = f'Заявка за продукт: {product}'
        email_message = f'''
        Име: {name}
        Имейл: {email}
        Търсен продукт: {product}
        Съобщение: {message}
        '''
        
        send_mail(
            subject,
            email_message,
            'noreply@yourdomain.com',
            ['pczone_helps@abv.bg'],  # Админ имейл
            fail_silently=False,
        )
        
        return JsonResponse({'success': True})
    
    return JsonResponse({'success': False, 'error': 'Невалидна заявка'})

@require_POST
def add_configuration_to_cart(request):
    if request.headers.get('x-requested-with') != 'XMLHttpRequest':
        return JsonResponse({'success': False, 'error': 'Невалидна заявка'}, status=400)
    
    try:
        data = json.loads(request.body)
        cart = _get_cart(request)
        
        # 1. Добавяме избраните компоненти
        components = [
            data.get('case_id'),
            data.get('cpu_id'),
            data.get('motherboard_id'),
            data.get('cooler_id'),
            data.get('ram1_id'),
            data.get('ram2_id'),
            data.get('gpu_id'),
            data.get('disk_id'),
            data.get('psu_id'),
            data.get('monitor_id'),
            data.get('keyboard_id'),
            data.get('mouse_id'),
            data.get('headset_id'),
        ]
        added_items = 0
        for pid in components:
            if pid and pid != '0':
                try:
                    product = Product.objects.get(id=pid)
                except Product.DoesNotExist:
                    continue
                cart_item, created = CartItem.objects.get_or_create(
                    cart=cart,
                    product=product,
                    defaults={'quantity': 1}
                )
                if not created:
                    cart_item.quantity += 1
                    cart_item.save(update_fields=['quantity'])
                added_items += 1
        
        # 2. Записваме избора на услуга сглобяване в самия Cart
        cart.assembly_required = bool(data.get('assembly_required'))
        cart.save(update_fields=['assembly_required'])
        
        # 3. Преизчисляваме общата цена (total_price вече включва и таксата за услуга)
        total_price = cart.total_price
        
        return JsonResponse({
            'success': True,
            'cart_item_count': cart.total_items,
            'added_items': added_items,
            'total_price': float(total_price),
            'assembly_required': cart.assembly_required,
        })
        
    except IntegrityError:
        return JsonResponse({
            'success': False,
            'error': 'Грешка при добавяне на артикула в количката.'
        }, status=400)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)
    
def product_detail_view(request, pk):
    product = get_object_or_404(Product, pk=pk)
    
    # Създаваме HTML за характеристиките базирано на съществуващите полета
    specs_html_parts = []
    
    if product.cpu_socket:
        specs_html_parts.append(f"<li>Сокет: {product.cpu_socket}</li>")
    
    if product.chipset:
        specs_html_parts.append(f"<li>Чипсет: {product.chipset}</li>")
    
    if product.tdp:
        specs_html_parts.append(f"<li>TDP: {product.tdp}W</li>")
    
    if product.memory_slots:
        specs_html_parts.append(f"<li>Слотове памет: {product.memory_slots}</li>")
    
    if product.max_memory:
        specs_html_parts.append(f"<li>Макс. памет: {product.max_memory}GB</li>")
    
    if product.memory_types.exists():
        memory_types = ", ".join([mt.name for mt in product.memory_types.all()])
        specs_html_parts.append(f"<li>Типове памет: {memory_types}</li>")
    
    if product.peripheral_type:
        specs_html_parts.append(f"<li>Тип периферия: {product.get_peripheral_type_display()}</li>")
    
    if specs_html_parts:
        specs_html = "<ul>" + "".join(specs_html_parts) + "</ul>"
    else:
        specs_html = "<p>Няма налични допълнителни характеристики.</p>"

    context = {
        'product': product,
        'specs_html': mark_safe(specs_html),
    }
    return render(request, 'shop/detail.html', context)

def product_request(request):
    if request.method == 'POST':
        searched = request.POST['searched_product']
        name     = request.POST['name']
        email    = request.POST['email']
        message  = request.POST.get('message', '')

        subject = f'Заявка за продукт: {searched}'
        body = (
            f'Име: {name}\n'
            f'Email: {email}\n'
            f'Търсен продукт: {searched}\n\n'
            f'Допл. информация:\n{message}'
        )
        from_email = settings.DEFAULT_FROM_EMAIL
        to_email   = ['pczone_helps@abv.bg']  # <- постави своя ABV/Gmail на админа

        try:
            send_mail(subject, body, from_email, to_email, fail_silently=False)
        except Exception as e:
            messages.error(request, 'Грешка при изпращане: ' + str(e))
        else:
            messages.success(request, 'Заявката е изпратена успешно.')
        return redirect(request.META.get('HTTP_REFERER', '/'))
    return render(request, 'shop/product_request_form.html')

@login_required
def stripe_pay_page(request):
    # Опитваме да прочетем amount от URL-то: /stripe/pay/?amount=170.00
    raw_amount = request.GET.get('amount', '0')
    try:
        # конвертираме в Decimal, иначе хвърляме „ConversionSyntax“
        amount = Decimal(raw_amount)
    except InvalidOperation:
        amount = Decimal('0')

    return render(request, 'shop/stripe_pay.html', {
        'STRIPE_PUBLISHABLE_KEY': settings.STRIPE_PUBLISHABLE_KEY,
        'amount': f'{amount:.2f}',    # подаваме като string с два знака
    })

@csrf_exempt
@login_required
def stripe_create_payment_intent(request):
    """
    POST JSON: { amount: <float в лева/евро>, currency: "bgn" }
    Връща { clientSecret: ... }.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Методът не е разрешен'}, status=405)

    try:
        data = json.loads(request.body)
        # сума в центове
        amount = int(Decimal(data['amount']) * 100)
        intent = stripe.PaymentIntent.create(
            amount=amount,
            currency=data.get('currency', 'bgn'),
            # опционално: metadata={'order_id': ...}
        )
        return JsonResponse({'clientSecret': intent.client_secret})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)

@login_required
def stripe_success(request):
    order = None
    order_id = request.GET.get('order_id') or request.session.pop('pending_order_id', None) 
    if order_id:
        order = get_object_or_404(Order, pk=order_id, user=request.user)
        order.status = 'paid'
        order.save()
    return render(request, 'shop/stripe_success.html', {'order': order})


@login_required
def stripe_cancel(request):
    order = None
    order_id = request.session.pop('pending_order_id', None)
    if order_id:
        order = get_object_or_404(Order, pk=order_id, user=request.user)
        order.status = 'cancelled'
        order.save()
    return render(request, 'shop/stripe_cancel.html', {'order': order})

@login_required
def checkout_view(request):
    """
    Показва формата за финализиране на поръчката.
    """
    # Слагаме количката, за да може да покажеш обща сума/детайли в шаблона, ако искаш
    cart = _get_cart(request)
    context = {
        'cart': cart,
    }
    return render(request, 'shop/checkout.html', context)

@login_required
@require_POST
def create_order(request):
    payment_method = request.POST.get('payment_method')
    cart = _get_cart(request)

    # 1) Създай Order в DB
    order = Order.objects.create(
        user=request.user,
        order_number=Order.generate_order_number(),
        email=request.user.email,
        phone=request.POST.get('shipping_phone', ''),
        shipping_name=request.POST.get('shipping_name', ''),
        shipping_address=request.POST.get('shipping_address', ''),
        shipping_city=request.POST.get('shipping_city', ''),
        shipping_postal_code=request.POST.get('shipping_postal_code', ''),
        shipping_country=request.POST.get('shipping_country', ''),
        status='pending',            # ще го коригираме по-долу
        subtotal=sum(item.quantity * item.product.price for item in cart.items.all()),
        shipping_amount=Decimal('0.00'),
        total_amount=Decimal('0.00'),
    )

    # Добави OrderItems и калкулирай реалното total
    total = Decimal('0.00')
    for ci in cart.items.select_related('product'):
        line_total = ci.quantity * ci.product.price
        OrderItem.objects.create(
            order=order,
            product=ci.product,
            quantity=ci.quantity,
            unit_price=ci.product.price,
            total_price=line_total
        )
        total += line_total

    order.subtotal = total
    order.total_amount = total
    order.save()

    # 2a) Ако е COD → потвърждаваме веднага
    if payment_method == 'cod':
        order.payment_method = 'cod'
        order.status = 'pending'    # Pending Payment
        order.save()
        cart.items.all().delete()
        return render(request, 'shop/order_confirmation.html', {'order': order})

    # 2b) Ако е Stripe → маркираме като card/pending, пускаме към терминала
    elif payment_method == 'stripe':
        order.payment_method = 'card'
        order.status = 'pending'    # или 'pending_card' ако искаш
        order.save()

        # Запазваме поръчката в сесия, за да я маркираме като paid после
        request.session['pending_order_id'] = order.id

        # Пренасочваме към страницата със Stripe терминала
        return redirect('stripe-create-session')

    # fallback
    return redirect('checkout')

@login_required
def order_history(request):
    """Показва история на поръчките на текущия потребител."""
    orders = Order.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'shop/order_history.html', {
        'orders': orders,
    })

@login_required
def order_detail(request, order_number):
    """Показва детайли за конкретна поръчка по нейния номер."""
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    return render(request, 'shop/order_detail.html', {
        'order': order,
    })

@login_required
def create_checkout_session(request):
    cart = _get_cart(request)
    # Сглобяваме line_items от количката
    line_items = []
    for ci in cart.items.select_related('product'):
        line_items.append({
            'price_data': {
                'currency': 'bgn',
                'product_data': {
                    'name': ci.product.name,
                },
                'unit_amount': int(ci.product.price * 100),
            },
            'quantity': ci.quantity,
        })

    # Създаваме Checkout Session
    session = stripe.checkout.Session.create(
        payment_method_types=['card'],
        line_items=line_items,
        mode='payment',
        success_url=request.build_absolute_uri(reverse('stripe-success')),
        cancel_url=request.build_absolute_uri(reverse('stripe-cancel')),
    )

    # Изчистваме количката (не е задължително, но обикновено го правим тук)
    cart.items.all().delete()

    return redirect(session.url)