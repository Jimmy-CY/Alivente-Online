from django.urls import path

from . import views
from . import views_calm as CALM
from . import views_cycle as CY
from . import views_photos as PH
from . import views_greeting as GR
from . import views_recipe as RC
from . import views_workouts as W

app_name = 'wellness'

urlpatterns = [
    path('', views.today, name='today'),
    path('welcome/', views.welcome, name='welcome'),
    path('habits/', views.habit_list, name='habit_list'),
    # WL-16 - tick what you forgot, up to a week back.
    path('habits/catch-up/', views.catch_up, name='catch_up'),
    path('habits/new/', views.habit_new, name='habit_new'),
    path('habits/<int:pk>/', views.habit_detail, name='habit_detail'),
    path('habits/<int:pk>/edit/', views.habit_edit, name='habit_edit'),
    path('habits/<int:pk>/check/', views.habit_check, name='habit_check'),
    path('habits/<int:pk>/<str:action>/', views.habit_action,
         name='habit_action'),
    # WL-2, 30 Oct 2026 - Journal and Body.
    path('journal/', views.journal_list, name='journal_list'),
    path('journal/new/', views.journal_new, name='journal_new'),
    path('journal/<int:pk>/', views.journal_detail, name='journal_detail'),
    path('journal/<int:pk>/edit/', views.journal_edit, name='journal_edit'),
    path('journal/<int:pk>/delete/', views.journal_delete,
         name='journal_delete'),
    path('body/', views.body_home, name='body'),
    path('body/weigh/', views.body_weigh, name='body_weigh'),
    path('body/measure/', views.body_measure, name='body_measure'),
    path('body/goal/', views.body_goal, name='body_goal'),
    path('body/<int:pk>/delete/', views.body_delete, name='body_delete'),
    # WL-19, 12 Nov 2026 - progress photos, and the download of everything.
    path('body/photos/', PH.photos_home, name='photos'),
    path('body/photos/new/', PH.photo_new, name='photo_new'),
    path('body/photos/compare/', PH.photo_compare, name='photo_compare'),
    path('body/photos/<int:pk>/', PH.photo_detail, name='photo_detail'),
    path('body/photos/<int:pk>/<str:size>.jpg', PH.photo_image,
         name='photo_image'),
    path('body/photos/<int:pk>/delete/', PH.photo_delete,
         name='photo_delete'),
    path('settings/export/', PH.export_page, name='export'),
    # PT-2, 12 Nov 2026 - a recipe from today's meals, inside Wellness.
    path('recipe/<int:recipe_id>/', RC.recipe, name='recipe'),
    # PT-4, 13 Nov 2026 - a greeting for today's celebration, by WhatsApp.
    path('greeting/<int:event_id>/', GR.greeting, name='greeting'),
    # PT-5, 13 Nov 2026 - asked through Wellness, so a phone's 30 days hold.
    path('greeting/<int:event_id>/write/', GR.greeting_write,
         name='greeting_write'),
    path('recipe/<int:recipe_id>/cooked/', RC.cooked, name='recipe_cooked'),
    # WL-3, 30 Oct 2026 - Workouts.
    path('workouts/', W.home, name='workouts'),
    path('workouts/kit/', W.kit, name='kit'),
    path('workouts/history/', W.history, name='workout_history'),  # RA80
    path('workouts/routines/new/', W.routine_edit, name='routine_new'),
    path('workouts/routines/<int:pk>/', W.routine_edit, name='routine_edit'),
    path('workouts/routines/<int:pk>/delete/', W.routine_delete,
         name='routine_delete'),
    path('workouts/start/', W.session_start, name='session_start'),
    # PT-1, 12 Nov 2026 - log a workout you already did.
    path('workouts/past/', W.session_past, name='session_past'),
    path('workouts/<int:pk>/live/', W.session_live, name='session_live'),
    path('workouts/<int:pk>/', W.session_detail, name='session_detail'),
    path('workouts/<int:pk>/add/', W.set_add, name='set_add'),
    path('workouts/<int:pk>/finish/', W.session_finish,
         name='session_finish'),
    # RB08 - continue a finished workout; change or remove an exercise in one.
    path('workouts/<int:pk>/continue/', W.session_continue,
         name='session_continue'),
    path('workouts/<int:pk>/exercise/<int:ex>/change/', W.block_change,
         name='block_change'),
    path('workouts/<int:pk>/exercise/<int:ex>/remove/', W.block_remove,
         name='block_remove'),
    path('workouts/<int:pk>/calories/', W.session_calories,
         name='session_calories'),
    path('workouts/<int:pk>/delete/', W.session_delete,
         name='session_delete'),
    path('workouts/sets/<int:pk>/', W.set_save, name='set_save'),
    path('workouts/sets/<int:pk>/delete/', W.set_delete, name='set_delete'),
    path('workouts/exercises/new/', W.exercise_new, name='exercise_new'),
    # WL-17 - your own exercises: edit, delete, hide.
    path('workouts/exercises/mine/', W.my_exercises, name='my_exercises'),
    path('workouts/exercises/<int:pk>/edit/', W.exercise_edit,
         name='exercise_edit'),
    path('workouts/exercises/<int:pk>/delete/', W.exercise_delete,
         name='exercise_delete'),
    path('workouts/exercises/<int:pk>/hide/', W.exercise_hide,
         name='exercise_hide'),
    path('workouts/exercises/<int:pk>/', W.exercise_detail,
         name='exercise_detail'),
    # CY-1, 30 Oct 2026 - the cycle tracker (opt-in). No pk anywhere:
    # every page is the signed-in person's own record.
    path('cycle/', CY.home, name='cycle'),
    path('cycle/log/', CY.log_day, name='cycle_log'),
    # CY-2, 31 Oct 2026 - one tap: started, ended, hide an idea.
    path('cycle/quick/', CY.quick, name='cycle_quick'),
    path('cycle/settings/', CY.settings_page, name='cycle_settings'),
    path('cycle/patterns/', CY.patterns, name='cycle_patterns'),
    path('cycle/report/', CY.report, name='cycle_report'),
    path('cycle/export/', CY.export, name='cycle_export'),
    path('cycle/delete/', CY.delete_all, name='cycle_delete'),
    # WL-7, 31 Oct 2026 - Calm: breathe, sit, guided (spoken).
    path('calm/', CALM.home, name='calm'),
    path('calm/breathe/', CALM.breathe, name='calm_breathe'),
    path('calm/sit/', CALM.sit, name='calm_sit'),
    path('calm/guided/', CALM.guided, name='calm_guided'),
    path('calm/guided/<slug:key>/', CALM.practice, name='calm_practice'),
    path('calm/done/', CALM.done, name='calm_done'),
    # RA37 - which recorded voice reads Guided, per person.
    path('calm/voice/', CALM.voice_set, name='calm_voice_set'),
    # WL-4a, 30 Oct 2026 - badges and Wellness settings.
    path('badges/', views.badges_page, name='badges'),
    # WL-10, 1 Nov 2026 - Insights.
    path('insights/', views.insights_page, name='insights'),
    path('badges/seen/', views.badges_seen, name='badges_seen'),
    path('settings/', views.settings_page, name='settings'),
    # WL-4b, 30 Oct 2026 - phone reminders.
    path('push/subscribe/', views.push_subscribe, name='push_subscribe'),
    path('push/unsubscribe/', views.push_unsubscribe,
         name='push_unsubscribe'),
    path('push/test/', views.push_test, name='push_test'),
    path('guide/', views.guide_page, name='guide'),
    path('tips/', views.tip_seen, name='tip_seen'),
    # The app shell - answered without a login; nothing personal in it.
    path('app/manifest.webmanifest', views.manifest, name='manifest'),
    path('app/sw.js', views.service_worker, name='service_worker'),
    path('app/<str:name>', views.asset, name='asset'),
    # RA36 - the recorded voice for Guided, one clip per line.
    path('app/voice/<str:key>/<str:name>', views.voice_clip, name='voice_clip'),
    # RA37 - each recorded voice in its own folder.
    path('app/voice/<str:slug>/<str:key>/<str:name>', views.voice_clip_of, name='voice_clip_of'),
]
