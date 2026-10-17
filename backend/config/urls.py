from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts import views as acc
from apps.files import agent_views as fa
from apps.files.views import FileViewSet
from apps.projects import views as proj
from apps.tracking import agent_views as ta
from apps.tracking import views as trk

router = DefaultRouter()
router.register('workers', acc.WorkerViewSet)
router.register('devices', acc.DeviceViewSet)
router.register('projects', proj.ProjectViewSet)
router.register('tasks', proj.TaskViewSet)
router.register('assignments', proj.AssignmentViewSet)
router.register('sessions', trk.SessionViewSet, basename='session')
router.register('reports', trk.ReportViewSet, basename='report')
router.register('events', trk.EventViewSet, basename='event')
router.register('files', FileViewSet, basename='file')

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
    path('api/dashboard', trk.DashboardView.as_view()),
    path('api/', include(router.urls)),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
