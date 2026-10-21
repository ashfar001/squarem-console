from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts import views as acc
from apps.files import agent_views as fa
from apps.files.views import FileViewSet, VersionDownloadView
from apps.finance import views as fin
from apps.health.views import health_view
from apps.finance import views_records as finrec
from apps.finance.audit import AuditListView
from apps.finance.csv_export import ExportCsvView
from apps.projects import views as proj
from apps.tracking import agent_views as ta
from apps.tracking import views as trk

router = DefaultRouter()
router.register('workers', acc.WorkerViewSet)
router.register('devices', acc.DeviceViewSet)
router.register('projects', proj.ProjectViewSet, basename='project')
router.register('tasks', proj.TaskViewSet, basename='task')
router.register('assignments', proj.AssignmentViewSet, basename='assignment')
router.register('sessions', trk.SessionViewSet, basename='session')
router.register('reports', trk.ReportViewSet, basename='report')
router.register('events', trk.EventViewSet, basename='event')
router.register('files', FileViewSet, basename='file')
# finance core (02)
router.register('worker-rates', fin.WorkerRateViewSet, basename='worker-rate')
# finance records (03)
router.register('expenses', finrec.ExpenseViewSet, basename='expense')
router.register('invoices', finrec.InvoiceViewSet, basename='invoice')
router.register('payments', finrec.PaymentViewSet, basename='payment')

agent = [
    path('devices/register', acc.RegisterDeviceView.as_view()),
    path('login', acc.AgentLoginView.as_view()),
    path('my-projects', ta.MyProjectsView.as_view()),
    path('sessions/start', ta.StartSessionView.as_view()),
    path('sessions/heartbeats', ta.HeartbeatsView.as_view()),
    path('sessions/<uuid:session_id>/stop', ta.StopSessionView.as_view()),
    path('projects/<int:project_id>/files', fa.ProjectFilesView.as_view()),
    path('files/<uuid:file_id>/checkout', fa.CheckoutView.as_view()),
    path('files/<uuid:file_id>/checkin', fa.CheckinView.as_view()),
    path('files/versions/<int:version_id>/download', fa.AgentVersionDownloadView.as_view()),
    path('files/upload-url', fa.UploadUrlView.as_view()),
    path('files/upload/<uuid:upload_id>', fa.UploadBlobView.as_view()),
    path('files/confirm', fa.ConfirmUploadView.as_view()),
    path('tasks/complete', ta.TaskCompleteView.as_view()),
    path('daily-report', ta.DailyReportView.as_view()),
    path('my-hours/today', ta.HoursTodayView.as_view()),
    path('events', ta.EventsView.as_view()),
]

urlpatterns = [
    path('admin/', admin.site.urls),
    path('agent/', include(agent)),
    path('api/auth/login', acc.StaffLoginView.as_view()),
    path('api/auth/me', acc.MeView.as_view()),
    path('api/auth/logout', acc.LogoutView.as_view()),
    path('api/dashboard', trk.DashboardView.as_view()),
    path('api/live', trk.LiveView.as_view()),
    path('api/hours', trk.HoursView.as_view()),
    path('api/hours.csv', trk.HoursCsvView.as_view()),
    path('api/alerts', trk.AlertsView.as_view()),
    path('api/files/versions/<int:version_id>/download', VersionDownloadView.as_view()),
    # finance core (02)
    path('api/finance/summary', fin.FinanceSummaryView.as_view()),
    path('api/projects/<int:pk>/finance', fin.ProjectFinanceView.as_view()),
    # finance records (03)
    path('api/expenses/<int:pk>/receipt', finrec.ExpenseViewSet.as_view({'get': 'receipt'})),
    path('api/finance/audit', AuditListView.as_view()),
    path('api/finance/export.csv', ExportCsvView.as_view()),
    # health (05)
    path('api/health', health_view),
    # app api (05)
    path('api/app/', include('apps.appapi.urls')),
    # telegram bot (06)
    path('api/telegram/', include('apps.telegram.urls')),
    path('api/', include(router.urls)),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # static (05): Django admin assets after collectstatic (Caddy proxies /static/ here; low traffic)
    from django.urls import re_path
    from django.views.static import serve as _serve_static
    urlpatterns += [re_path(r'^static/(?P<path>.*)$', _serve_static, {'document_root': settings.STATIC_ROOT})]
