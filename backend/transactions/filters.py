import django_filters

from .models import Category, Transaction


def own_categories(request):
    """Categories the filter may match: only the requesting user's own."""
    if request is None or not request.user.is_authenticated:
        return Category.objects.none()
    return Category.objects.filter(user=request.user)


class TransactionFilter(django_filters.FilterSet):
    # The default filter validates ?category=<id> against Category.objects.all():
    # another user's id gave 200 [] while a missing id gave 400, revealing which
    # ids exist. Scoping the choices makes both answer 400 "invalid choice".
    category = django_filters.ModelChoiceFilter(queryset=own_categories)

    class Meta:
        model = Transaction
        fields = ['category', 'transaction_type', 'date']
