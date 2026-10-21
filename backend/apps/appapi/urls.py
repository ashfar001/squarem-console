"""`/api/app/` routes (plan 05 I2/I3)."""
from django.urls import path

from . import views as v

urlpatterns = [
    path('bootstrap', v.BootstrapView.as_view()),
    path('finance', v.FinanceView.as_view()),
    path('projects', v.ProjectsView.as_view()),
    path('projects/<int:pk>', v.ProjectDetailView.as_view()),
    path('tasks', v.TasksView.as_view()),
    path('tasks/<int:pk>', v.TaskDetailView.as_view()),
    path('people', v.PeopleView.as_view()),
    path('people/<int:pk>', v.PersonDetailView.as_view()),
    path('rates', v.RatesView.as_view()),
    path('devices/<int:pk>', v.DeviceDetailView.as_view()),
    path('alerts/read', v.AlertsReadView.as_view()),
    path('alerts/<int:pk>/acknowledge', v.AlertAckView.as_view()),
    path('expenses', v.ExpensesView.as_view()),
    path('expenses/<int:pk>', v.ExpenseDetailView.as_view()),
    path('expenses/<int:pk>/receipt', v.ExpenseReceiptView.as_view()),
    path('expenses/<int:pk>/approve', v.ExpenseDecideView.as_view(approve=True)),
    path('expenses/<int:pk>/reject', v.ExpenseDecideView.as_view(approve=False)),
    # plan 06: site visits and telegram
    path('site-visits', v.SiteVisitsView.as_view()),
    path('site-visits/', v.SiteVisitsView.as_view()),
    path('site-visits/<int:pk>', v.SiteVisitDetailView.as_view()),
    path('site-visits/<int:pk>/approve', v.SiteVisitDecideView.as_view(approve=True)),
    path('site-visits/<int:pk>/reject', v.SiteVisitDecideView.as_view(approve=False)),
    path('site-visits/photos/<int:pk>/download', v.SiteVisitPhotoView.as_view()),
    path('people/<int:pk>/telegram-code', v.PersonTelegramCodeView.as_view()),
    path('people/<int:pk>/telegram', v.PersonTelegramView.as_view()),
    path('telegram/status', v.TelegramStatusView.as_view()),
    path('telegram/test', v.TelegramTestView.as_view()),
    path('invoices', v.InvoicesView.as_view()),
    path('invoices/<int:pk>', v.InvoiceDetailView.as_view()),
    path('invoices/<int:pk>/send', v.InvoiceSendView.as_view()),
    path('invoices/<int:pk>/cancel', v.InvoiceCancelView.as_view()),
    path('payments', v.PaymentsView.as_view()),
    path('files', v.FilesView.as_view()),
    path('files/versions/<int:version_id>/download', v.VersionDownloadView.as_view()),
]
