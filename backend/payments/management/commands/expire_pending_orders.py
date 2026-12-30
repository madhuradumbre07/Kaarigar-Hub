from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from payments.models import Order
from payments.services import release_order_stock, transition_order_status


class Command(BaseCommand):
    help = 'Expire overdue unpaid marketplace orders and release reserved stock.'

    def handle(self, *args, **options):
        order_ids = list(Order.objects.filter(
            status=Order.Status.PENDING_PAYMENT,
            expires_at__lte=timezone.now(),
        ).values_list('pk', flat=True))
        expired_count = 0
        for order_id in order_ids:
            with transaction.atomic():
                order = Order.objects.select_for_update().get(pk=order_id)
                if not order.is_expired:
                    continue
                release_order_stock(order)
                transition_order_status(
                    order,
                    Order.Status.EXPIRED,
                    {'stock_reserved'},
                )
                expired_count += 1
        self.stdout.write(self.style.SUCCESS(f'Expired {expired_count} pending order(s).'))
