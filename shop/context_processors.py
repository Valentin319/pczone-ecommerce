from .models import Category

def categories(_):
    return {
        'categories': Category.objects.filter(is_active=True).order_by('name')
    }
