from rest_framework import serializers
from .models import Category, Transaction

class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'user']
        read_only_fields = ['user']

    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)

class OwnCategoryField(serializers.PrimaryKeyRelatedField):
    """A category id that must belong to the user making the request.

    DRF's default field looks the id up in Category.objects.all(), which let a
    user attach (and read the name of) another user's category. Scoping the
    queryset makes a foreign id fail exactly like a non-existent one, so the
    response does not even reveal whether that id exists.
    """

    def get_queryset(self):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return Category.objects.none()
        return Category.objects.filter(user=request.user)


class TransactionSerializer(serializers.ModelSerializer):
    category = OwnCategoryField(allow_null=True, required=False)
    # ReadOnlyField silently drops the key when category is None; a CharField
    # with allow_null/default keeps the response shape stable (null instead).
    category_name = serializers.CharField(source='category.name', read_only=True,
                                          allow_null=True, default=None)

    class Meta:
        model = Transaction
        fields = ['id', 'amount', 'transaction_type', 'date', 'description', 'category', 'category_name', 'created_at', 'updated_at']

    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)


class SuggestCategoryInputSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=500)  # blank/whitespace-only is rejected
    transaction_type = serializers.ChoiceField(choices=Transaction.TRANSACTION_TYPES,
                                               required=False)
