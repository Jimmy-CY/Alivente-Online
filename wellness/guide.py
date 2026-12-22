# -*- coding: utf-8 -*-
"""wellness/guide.py - WL-1, 30 Oct 2026. Help that lives in the screens.

Demetri, 30 Oct: "an easy way to guide users through how to do something
... kind of like a help, but better". Four layers, all here as data:

    1. WELCOME   - three cards on the first visit, then a starter set.
    2. GUIDED    - adding a habit is four short questions (the template).
    3. TIPS      - one calm bubble the first time you meet a feature, at
                   most one per visit, gone for good once tapped.
    4. THE GUIDE - the ? in the corner: short how-tos, and "show me the
                   tips again".

Later sections add their own tips and how-tos to these lists.
"""

WELCOME = [
    {'title': 'A quiet place for your day',
     'body': 'Small habits, a little reflection, steady progress. '
             'Everything here is yours alone - nobody else can see it.'},
    {'title': 'One tap when it is done',
     'body': 'Tap a habit when you have done it. That is the whole job. '
             'On a hard day, the small version counts too.'},
    {'title': 'Missed a day? That is fine',
     'body': 'Nothing resets to zero and nothing turns red. Streaks are '
             'counted in weeks, and the first two missed days each month '
             'are forgiven.'},
]

# The starter set: tap two or three and Today is never empty.
STARTERS = [
    {'key': 'walk', 'name': 'Walk', 'kind': 'duration', 'target': 30,
     'schedule': 'per_week', 'per_week': 5, 'time_of_day': 'afternoon',
     'tiny_version': '10 minutes'},
    {'key': 'water', 'name': 'Glass of water', 'kind': 'yes_no',
     'schedule': 'daily', 'time_of_day': 'morning',
     'cue': 'wake up'},
    {'key': 'stretch', 'name': 'Morning stretch', 'kind': 'duration',
     'target': 5, 'schedule': 'daily', 'time_of_day': 'morning',
     'tiny_version': 'one stretch'},
    {'key': 'read', 'name': 'Read', 'kind': 'count', 'target': 10,
     'unit': 'pages', 'schedule': 'daily', 'time_of_day': 'evening',
     'tiny_version': 'one page'},
    {'key': 'screens', 'name': 'Screens off by 22:30', 'kind': 'yes_no',
     'schedule': 'daily', 'time_of_day': 'evening'},
    {'key': 'strength', 'name': 'Strength training', 'kind': 'duration',
     'target': 15, 'schedule': 'per_week', 'per_week': 3,
     'time_of_day': 'morning', 'tiny_version': 'one set',
     'auto_from': 'workout'},
    # WL-7 - ticked by Calm minutes.
    {'key': 'meditate', 'name': 'Meditate', 'kind': 'duration',
     'target': 10, 'schedule': 'daily', 'time_of_day': 'morning',
     'tiny_version': 'one minute of breathing', 'auto_from': 'calm'},
]

# key -> words. The view shows the first unseen tip the page qualifies for.
TIPS = {
    'today_tap': 'Tap a habit when you have done it. Tap again to undo.',
    'today_ring': 'The ring fills as you go. There is no prize for 100% - '
                  'a good start is a good day.',
    'detail_week': 'Tap any of the last seven days to fill in one you '
                   'forgot.',
    'detail_calendar': 'Green is done, a grey outline is missed, faint is '
                       'rest. The first two missed days a month are '
                       'forgiven.',
    'new_examples': 'Tap an example to use it, or type your own.',
    # WL-2
    'journal_private': 'Your journal is locked before it is saved. Nobody '
                       'else can read it - not even an administrator.',
    'journal_mood': 'Add a mood when you write, and a gentle line of your '
                    'month appears here after a few days.',
    'body_trend': 'The big number is your trend, not today\'s scale. A '
                  'heavy morning barely moves it - that is the point.',
    # WL-3
    'workout_routine': 'Start with a routine: a saved workout you can '
                       'start in one tap, with last time\'s numbers waiting.',
    'workout_previous': 'The grey numbers are last time. Beat them by a rep '
                        'or a little weight and you are making progress.',
    # CY-1
    'cycle_private': 'Your cycle log is locked before it is saved - every '
                     'day and every setting. Only you can open it.',
    'cycle_log': 'Log the first day you bleed, then each day after. '
                 'Symptoms are optional - log only what helps you.',
}

HOWTO = [
    {'q': 'How do streaks work here?',
     'a': 'Streaks count whole weeks, not days. A week is met when you did '
          'every planned day (the first two missed days a month are '
          'forgiven), or reached your '
          'number for a "times a week" habit. This week can add to your '
          'streak, but never breaks it - it is not over yet.'},
    # WL-12, 1 Nov 2026 - three marks (Demetri, 12:24).
    {'q': 'What do Done, Missed and Rest mean?',
     'a': 'You only ever tick a day or save its amount - Wellness marks the '
          'rest once each day is over. Done (green): you did it, or reached '
          'your amount. Missed (a grey outline, never red): a planned day '
          'not done. Rest (faint): a day the habit was not due - outside '
          'your chosen days, or any day of a "times a week" habit you did '
          'not use. Today is never missed; it is not over yet.'},
    {'q': 'Will a missed day spoil my streak?',
     'a': 'Not the first two each month. For every-day and chosen-day '
          'habits the first two missed days in a calendar month are '
          'forgiven automatically: they still show as Missed, but your week '
          'stays whole. From the third, a missed day ends that week\'s run. '
          '"Times a week" habits only need the number each week, so they '
          'have no missed days at all.'},
    {'q': 'What does "established" mean?',
     'a': 'After 66 days at 80% or better, a habit is usually part of you. '
          'We offer to mark it established; it moves to a quiet list, off '
          'Today and with no reminders. "Bring back to Today" undoes it.'},
    {'q': 'How do I fill in a day I forgot?',
     'a': 'Easiest: Habits > Catch up (or "Catch up" under your habits on '
          'Today). Pick the day and tick everything you did - up to a week '
          'back. For one habit: open the habit. The row of the last seven '
          'days takes a tap on '
          'any day. For a minutes or count habit, the tap puts that day in '
          'the box below - type the amount and Save; 0 clears it. Today and '
          'the six days before it. Ticking a day before the habit began '
          'moves its start back to that day.'},
    {'q': 'How do I take a break from a habit?',
     'a': 'Open the habit and choose Pause. It leaves Today, its reminders '
          'stop, and the paused days are Rest - nothing counts against it, '
          'not even a challenge, until you resume. Archive puts it away '
          'altogether, history kept; Restore brings it back.'},
    {'q': 'Can anyone else see my Wellness?',
     'a': 'No. Everything here belongs to your login alone - not other '
          'members of the household, and not an administrator.'},
    {'q': 'Who can read my journal?',
     'a': 'Only you. Every entry is locked (encrypted) before it is saved, '
          'so even someone looking at the database sees scrambled text. '
          'The Monday email never mentions your journal at all.'},
    {'q': 'Why is my trend weight not my scale weight?',
     'a': 'Your weight swings by a kilo or more from day to day with water '
          'and food. The trend is a smoothed average where each day counts '
          'a little, recent days most. It tells you which way you are '
          'really going; one heavy morning hardly moves it.'},
    {'q': 'How often should I weigh in?',
     'a': 'Daily gives the smoothest trend, three times a week is plenty. '
          'What matters most is the same conditions: morning, after the '
          'bathroom, before food.'},
    {'q': 'How does Wellness suggest the next weight?',
     'a': 'Each exercise in a routine has its reps - say 3 x 10. Do every '
          'rep on every set and the next workout suggests the next weight '
          'up that you own (set your kit under My equipment) - "Try 22 kg '
          'today". Miss some and it keeps the weight until you get them all. '
          'Prefer a range, say 8 to 12? Tap "Aim for a range instead": the '
          'top of it then drives the next weight. Reps only: every rep '
          'suggests one more. A hold like a plank: held in full, a little '
          'longer. Cardio, dance and sports are not pushed.'},
    # WL-17, 12 Nov 2026 - Workouts.
    {'q': 'Set up: a routine with your starting numbers',
     'a': 'Each exercise asks for what fits it, starting from sensible '
          'numbers you only change where you differ.',
     'steps': [
         'Workouts > New routine. Name it, then Next: add exercises.',
         'Pick an exercise and tap Add it. It opens highlighted: "Set your '
         'starting numbers".',
         'Weights: sets, reps, a starting weight and rest (3 x 10 at 20 kg, '
         'rest 90 s). A plank: seconds. Zumba, padel, a run: minutes.',
         'Add the next one the same way, then Save routine.']},
    {'q': 'Set up: edit or delete an exercise you made',
     'a': 'Only your own - the built-in ones stay as they are.',
     'steps': [
         'Workouts > My exercises, then Edit beside it.',
         'Change the name, group (Sports, Cardio...) or kit. How it is '
         'counted can change only until you log it.',
         'At the bottom: Delete. Wellness says first where it is used.',
         'Logged in a workout? Hide it instead - it leaves the lists and '
         'routines, and your past workouts keep it.']},
    # WL-18, 12 Nov 2026 - drag to order, the goal date, mood search.
    {'q': 'How do I change the order of exercises in a routine?',
     'a': 'Open the routine and drag an exercise by its grip (the dots on '
          'the left of its name) to where you want it. The order is saved as '
          'soon as you let go. The arrows do the same, one step at a time.'},
    {'q': 'Set up: a goal weight with a date',
     'a': 'Body tells you what you need each week to get there, and whether '
          'your trend is on track.',
     'steps': [
         'Body > Goal and height.',
         'Type your goal weight, then pick the date under "By when".',
         'Save. Under your goal, Body shows the kilos a week you need, and '
         'after two weeks of weigh-ins whether you are on track.',
         'More than a kilo a week? Body says so - a later date is kinder.']},
    # PT-1, 12 Nov 2026 - Personal Today; a workout logged afterwards.
    {'q': 'What is At home today?',
     'a': 'A card at the top of Today with the rest of your Alivente: who '
          'celebrates today (tap them for a greeting Claude writes, in '
          'English or Greek, to send by WhatsApp), every meal planned for '
          'today and your own '
          'documents due for renewal - from six months before they expire, '
          'or the nine or twelve chosen under Remind me. Tap a recipe to '
          'open it here, with Cook mode. The card only appears when there '
          'is something to say. Turn it off under the cog, Your sections.'},
    {'q': 'Set up: log a workout you already did',
     'a': 'For a run this morning, or a session yesterday you forgot to '
          'log.',
     'steps': [
         'Workouts > Log a past workout.',
         'Pick the day, when it started and how many minutes it took. '
         'Choose a routine if it was one.',
         'Tap Next, tick what you did - a run is one line with its km and '
         'minutes - and Finish.',
         'Add your watch\'s calories afterwards as usual.']},
    # WL-19, 12 Nov 2026 - progress photos and the download.
    {'q': 'Set up: progress photos',
     'a': 'Same spot, same light, same clothes, every few weeks. Front and '
          'side are the most useful.',
     'steps': [
         'Body > Progress photos > Add a photo.',
         'Tap Take a photo to use the camera, or Choose from gallery.',
         'Pick Front, Side, Back or Other and Save. It is locked like '
         'your journal - only you can see it.',
         'Later: Compare two photos to see them side by side, with the days '
         'between and your trend weight on each.']},
    {'q': 'Can I download everything I put into Wellness?',
     'a': 'Yes. Settings > Download your data gives one ZIP file with a '
          'spreadsheet for habits and every ticked day, weigh-ins and '
          'measurements, workouts and sets, Calm, your journal and your '
          'cycle days - and your photos if you tick the box. The download '
          'is not locked, so keep it somewhere private.'},
    {'q': 'How do I find old journal entries by mood?',
     'a': 'Journal > Search your journal, then tap a mood - Low to Great. '
          'Each one shows how many entries have it, and the list changes at '
          'once. Tap Clear to see everything again.'},
    {'q': 'Where do sports and dance go?',
     'a': 'Padel, tennis, squash, netball, soccer and other games are under '
          'Sports; dance, Zumba and spin class under Cardio. They are timed '
          'in minutes - "1 x 90 min" - and add your watch\'s calories at '
          'the end as usual.'},
    {'q': 'What counts as a record?',
     'a': 'Your heaviest weight on an exercise, the most reps at a weight, '
          'your best estimated one-rep max, or your longest time or distance. '
          'The first time you do an exercise sets the bar; after that, '
          'beating it gets a star.'},
    # WL-11, 1 Nov 2026 - workout calories.
    {'q': 'Can I record the calories I burnt in a workout?',
     'a': 'Yes. When you finish, tap + Add calories at the top and type '
          'the number your watch shows. It is optional; you can add or '
          'change it later by opening the workout from Recent workouts. '
          'Wellness does not estimate calories itself - a guess from weight '
          'and time is far rougher than your watch, which measures your '
          'heart rate.'},
    {'q': 'Can a habit tick itself when I train?',
     'a': 'Yes. On the habit\'s page choose Edit, and under "Tick it for '
          'me" choose "When I finish a workout". Finishing a workout with at '
          'least one ticked set then ticks it for that day.'},
    # CY-3, 31 Oct 2026 - deeper cycle tracking.
    {'q': 'Can I log my mood, sleep or my own things in the cycle tracker?',
     'a': 'Yes. In Cycle settings, under More to log, switch on mood, '
          'energy, sleep, sex, discharge or your own tags (type them, '
          'separated '
          'by commas). They appear in Log today, and Patterns shows how '
          'they follow your cycle. All of it is locked like the rest.'},
    {'q': 'What are PMS days?',
     'a': 'After three periods with symptoms logged, the calendar shades '
          'the days before each expected period when your symptoms usually '
          'begin - lilac. The calendar looks six months ahead.'},
    # CY-5, 17 Nov 2026 - the Cycle Tracker redesign.
    {'q': 'What do the colours on the cycle pages mean?',
     'a': 'Red is your period, darker for a heavier flow - spotting, '
          'light, medium, heavy and very heavy. Dashed pink is when the '
          'next one is expected, lilac the PMS days, blue the fertile '
          'estimate and dark blue the likely ovulation day (both only if '
          'you turned them on). The ring shows the same for this cycle, '
          'one bead a day. The softer pinks are on the cycle pages only.'},
    {'q': 'Can I see the likely ovulation day?',
     'a': 'Yes. In Cycle settings turn on the fertile estimate, then "Also '
          'show the likely ovulation day". It is counted about 14 days '
          'back from your next expected period and shown in dark blue. It '
          'is an estimate, not contraception - never rely on it to prevent '
          'a pregnancy.'},
    {'q': 'Can I track sex, and who sees it?',
     'a': 'Yes, if you switch Sex on under More to log: protected, '
          'unprotected, none, and how your drive is. Only you see it, only '
          'in Log a day - it never shows in a day\'s summary, the doctor '
          'report, a reminder or an email, and it is locked like the '
          'rest.'},
    {'q': 'Can Wellness remind me to take my pill?',
     'a': 'Yes. In Cycle settings set a daily pill reminder time. Like '
          'every cycle reminder it only says "A Wellness reminder". You can '
          'also ask for a nudge to log once your period is due.'},
    # CY-4 / WL-10, 1 Nov 2026 - perimenopause mode and Insights.
    {'q': 'Is there a perimenopause mode?',
     'a': 'Yes. In Cycle settings choose In perimenopause. Predictions '
          'become a rough, wider guide and never say late, the phases give '
          'way to ideas for these years (strength, bones, cooler nights), '
          'and hot flushes, night sweats, brain fog and more are added to '
          'Log today and to Patterns.'},
    {'q': 'What is Insights?',
     'a': 'A page with up to eight weeks side by side (from your first '
          'week, growing to eight) - habits done, '
          'mood, Calm minutes, workouts, workout calories, your weight trend '
          'and, with the cycle tracker on, mood by phase - and, once '
          'you have added moods in the journal, what goes with your better '
          'days. Patterns, not proof. Find it at the bottom of Today or in '
          'Settings.'},
    # CY-2, 31 Oct 2026 - cycle phases.
    {'q': 'What are the cycle phases?',
     'a': 'Four stretches of a cycle: menstrual (your period), follicular '
          '(from your period to ovulation), ovulation, and luteal (from '
          'ovulation to your next period). How you feel in each varies a '
          'lot from person to person. Wellness '
          'estimates them from your own averages, so they sharpen as you '
          'log. With very irregular cycles, pregnancy or hormonal '
          'contraception it shows the day only.'},
    {'q': 'What are the ideas on the cycle page?',
     'a': 'A few things to do, move and eat, loosely matched to the phase - '
          'each with why and how. Some are well supported (heat and gentle '
          'exercise for period pain, iron while you bleed); most are simply '
          'good habits on any day. Research shows people vary a lot, so go '
          'by how you feel. They are ideas, not rules, and not medical '
          'advice. Hide any you do not want; "Show the ideas you hid" '
          'brings them back.'},
    # WL-9, 31 Oct 2026 - your sections.
    {'q': 'Can I hide the parts I do not use?',
     'a': 'Yes. Tap the cog, open Your sections and switch off any of '
          'Habits, Journal, Calm, Workouts, Body and the cycle tracker. A '
          'section switched off leaves Today and the bottom bar and sends '
          'no reminders. Nothing is deleted - switch it back on and it is '
          'all there.'},
    # WL-8, 31 Oct 2026 - challenges.
    {'q': 'How do challenges work?',
     'a': 'A challenge is a habit with a finish line, and it follows how '
          'often the habit is done. Every day: 7, 14, 21 or 30 days, or '
          'your own number (2 to 365); only the days you do count, so '
          'Today shows "Day 12 of 30". Times a week or chosen days: 4, 6, '
          '8 or 12 weeks, or your own number (2 to 52), counted in weeks. '
          'Choose "Make it a challenge" when you add or edit a habit, or '
          'tap one of the challenges to try.'},
    # WL-12, 1 Nov 2026 - weekly challenges.
    {'q': 'How does a weekly challenge work?',
     'a': 'Say Run, 30 minutes, 4 times a week, for 12 weeks. Weeks run '
          'Monday to Sunday. A week counts once it has 4 runs of at least '
          '30 minutes, on any days you like - "Week 3 of 12 - 2 of 4 this '
          'week". One square per week fills as the week fills. Twelve '
          'counted weeks and it is finished. Start mid-week and the first '
          'week asks for its share (begun on a Thursday: 2 runs). For chosen days '
          '(say Mon, Wed, Fri), a week counts when each chosen day is done '
          '- the first two missed days a month are forgiven.'},
    {'q': 'What happens if I miss a day of a challenge?',
     'a': 'Nothing is lost. Wellness asks once: carry on, and the finish '
          'moves out by a day, or start again from today. Missed a few in a '
          'row? You can pause it for now too. A weekly challenge asks the '
          'same when a week falls short: carry on (the finish moves out a '
          'week) or start again this week. When you finish, keep it as a '
          'habit, go again, or let it go.'},
    # WL-7, 31 Oct 2026 - Calm.
    {'q': 'What is Calm?',
     'a': 'A few quiet minutes: Breathe, with a circle to breathe along '
          'to; Guided, short practices read aloud by your phone; and Sit, '
          'a quiet timer with bells. It all runs on your phone - nothing '
          'you hear is sent anywhere, and only the minutes are kept.'},
    {'q': 'How do I choose the voice for Guided practices?',
     'a': 'Wellness uses your phone\'s own voice. First just try a '
          'practice - if the voice sounds right, there is nothing to do. '
          'If not, on the Guided page tap "Voice" to pick another and hear '
          'it. On a Samsung, more voices are '
          'in the phone\'s Settings, General management, Text-to-speech: '
          'choose Google, then Install voice data, English, and pick a '
          'female voice. Earphones help.'},
    # RA36, 29 Nov 2026 - the recorded voice, and more practices.
    {'q': 'Whose voice reads the Guided practices?',
     'a': 'A calm, natural voice, recorded once for Wellness and kept with '
          'the app - so it sounds the same on every phone, and nothing is '
          'sent anywhere while you listen. Choose your default voice on the '
          'Guided page - press Listen to hear each one; it is kept with your '
          'account, on every device. To try another voice just once, pick it '
          'on the practice\'s start screen (and Make this my default, if you '
          'like it). Or choose Phone voice for your phone\'s own. If a '
          'recording cannot play, your '
          'phone\'s own voice reads that line instead. If Listen is silent, '
          'check your phone is not on silent and the volume is up. Under More practices '
          'on the Guided page there are free meditations with a real '
          'person\'s voice (UCLA Mindful, the Free Mindfulness Project); '
          'they open in your browser.'},
    {'q': 'Can Calm tick a habit?',
     'a': 'Yes. Edit the habit and under "Tick it for me" choose "When I '
          'spend time in Calm". A minutes habit counts your Calm minutes '
          'towards its target; any other habit is ticked by a session.'},
    {'q': 'Why does Wellness keep me logged in?',
     'a': 'On your phone, Wellness stays logged in for 30 days from your '
          'last visit, so a morning tick is one tap. The rest of Alivente '
          'still asks you to log in again after an hour - property and '
          'finance stay as protected as they were.'},
    {'q': 'Is there a cycle tracker?',
     'a': 'Yes, and it is off until you turn it on. Tap the cog at the top '
          'right, open Your sections and tick Cycle tracker. It then gets '
          'its own tab. '
          'Turning it off hides it again and keeps your log, locked.'},
    {'q': 'Who can see my cycle log?',
     'a': 'Only you. The whole log - every day, every symptom, every '
          'setting - is locked before it is saved. It never appears in an '
          'email, and a reminder only ever says "A Wellness reminder".'},
    {'q': 'How does Wellness predict my next period?',
     'a': 'From the middle of your last six cycles, shown as a window of '
          'a few days that widens when your cycles vary. A first guess '
          'appears after one full cycle and steadies from two. Pregnancy '
          'and hormonal-contraception '
          'modes switch predictions off.'},
    {'q': 'What is the fertile estimate?',
     'a': 'A rough window of days counted back from your next expected '
          'period. It is off unless you turn it on, and it is an estimate, '
          'not contraception - never rely on it to prevent a pregnancy.'},
    {'q': 'How do I keep or delete my cycle log?',
     'a': 'In the cycle tracker\'s settings: Download my log saves it all '
          'as a file, and Delete everything removes every day and setting '
          'at once.'},
    {'q': 'How do badges work?',
     'a': 'A badge marks something you did - a first tick, four good '
          'weeks, ten workouts. Once earned it is yours for good: missing '
          'a day never takes one away. See them all under Your badges.'},
    {'q': 'What is in the Monday email?',
     'a': 'If you turn it on in Settings: last week\'s habits, workouts '
          '(with calories, if you added them), your weight trend and any new '
          'badges. Never your journal and '
          'never your cycle log. It goes only to your own address.'},
    {'q': 'How do reminders work?',
     'a': 'In Settings, tap "Turn on reminders here" on each phone and '
          'allow it. Then give a habit a reminder time when you edit it, '
          'or set times for the evening check-in and the weigh-in. '
          'Nothing is sent once a thing is done, and each reminder comes '
          'once a day at most. On iPhone, use the Wellness app on your '
          'home screen.'},
    # WL-25 / QL-1, 17 Nov 2026 - no quote twice until all have been seen.
    {'q': 'Will I see the same quote again?',
     'a': 'Not until you have seen them all. The library holds 240 real '
          'quotes, each with its source, and Wellness keeps a note of the '
          'ones you have been shown. Each day\'s quote comes from the ones '
          'you have not seen yet; once you have seen all 240, it starts '
          'again from the beginning. The quote stays the same all day, '
          'on every device.'},
    {'q': 'Where does the line under the quote come from?',
     'a': 'Claude picks one quote from the same library of real quotes '
          '(only from the ones you have not seen yet) and '
          'writes one short line under it, labelled "A line from Claude". '
          'It sees only your first name, today\'s habit names and how the '
          'week has gone - never your journal, weight or cycle log. Turn '
          'it off in Settings (the cog at the top right).'},
    {'q': 'How do I put Wellness on my phone?',
     'a': 'iPhone: open Wellness in Safari, tap Share, then "Add to Home '
          'Screen". Android: open it in Chrome and tap "Install app" or '
          '"Add to Home screen" in the menu. It then opens full screen, '
          'like an app.'},
]


# ==========================================================================
# WL-13, 1 Nov 2026 - deeper help. Demetri, 17:26: "Make sure that all the
# Help is relevant and updated. Can we improve the Help by giving even more
# how-to's tips and help to set up tricky items?"
#
#   - Step-by-step set-ups for the tricky things ('steps': numbered, said
#     with the real button names), and a "When something is not working"
#     group for the problems people actually hit on a Samsung.
#   - Every question belongs to a topic, so the guide and the General tab
#     read as groups instead of one long list.
# ==========================================================================
HOWTO += [
    # ---- Getting set up
    {'q': 'Set up: put Wellness on a Samsung phone',
     'a': 'About a minute. Once it is on your home screen it opens full '
          'screen, like an app.',
     'steps': [
         'Open Chrome and go to www.alivente.online. Log in.',
         'Tap the three lines at the top right, then Personal, then '
         'Wellness.',
         'Tap Chrome\'s menu (the three dots), then "Add to Home screen" '
         'and Install.',
         'Open Wellness from the new icon from now on - not from Chrome.']},
    {'q': 'Set up: sign in with your fingerprint',
     'a': 'Do this once on each phone. After that, the login page offers '
          '"Sign in with fingerprint" - no password to type.',
     'steps': [
         'Make sure your phone itself unlocks with a fingerprint.',
         'On www.alivente.online, tap the three lines at the top right, '
         'then your initials (or photo) to open your profile.',
         'Tap "Add a passkey on this device" and follow the phone\'s '
         'prompt.',
         'Next time, on the login page tap "Sign in with fingerprint".']},
    {'q': 'Set up: reminders on a Samsung',
     'a': 'Reminders are switched on phone by phone. Samsung phones also '
          'put apps to sleep to save battery, which can hold reminders '
          'back - step 4 stops that.',
     'steps': [
         'In Wellness, tap the cog, then "Turn on reminders here", and '
         'tap Allow when the phone asks.',
         'Tap "Send me a test". It should arrive within a minute.',
         'Under "What to remind me about", set the evening check-in and '
         'weigh-in times. For a habit, give it a reminder time when you '
         'edit it.',
         'Phone Settings > Apps > Chrome > Battery: choose Unrestricted. '
         'Do the same for Wellness if it is listed.']},
    {'q': 'Set up: the long-press shortcuts',
     'a': 'Press and hold the Wellness icon for Breathe, the evening '
          'check-in and Weigh in. If nothing appears, your icon is older '
          'than the shortcuts.',
     'steps': [
         'Press and hold the Wellness icon and choose Uninstall or Remove. '
         'Nothing in Wellness is lost - it all lives on Alivente.',
         'Add it to the home screen again (see "Put Wellness on a Samsung '
         'phone").',
         'Press and hold the new icon - the shortcuts are there.']},
    # ---- Habits and challenges
    {'q': 'Set up: a weekly challenge (Run 4 times a week)',
     'a': 'A challenge on a times-a-week habit counts weeks.',
     'steps': [
         'Habits > Add a habit. Name it Run.',
         'How do you count it? Minutes, and "Done when I reach" 30.',
         'How often? Times a week, then 4.',
         'Make it a challenge: 8 or 12 weeks, or Own and type a number.',
         'Each day you run, tap Run on Today - that records your 30 '
         'minutes. Ran longer? Open Run, type the minutes, Save.',
         'Four runs in a Monday-to-Sunday week and that week is done; Run '
         'leaves Today until Monday. Begun mid-week? The first week asks '
         'for its share.']},
    {'q': 'Set up: a habit that ticks itself',
     'a': 'A habit can be ticked for you by a finished workout or by Calm.',
     'steps': [
         'Open the habit and tap Edit (or make a new one).',
         'Under "Tick it for me", choose "When I finish a workout" or "When '
         'I spend time in Calm".',
         'Save. A minutes habit counts your Calm minutes towards its aim; '
         'any other habit is ticked by the session.']},
    {'q': 'How do I change a minutes habit for an earlier day?',
     'a': 'Open the habit and tap the day in "The last seven days". The box '
          'below changes to that day - type the minutes and Save. 0 clears '
          'it. Less than your aim is kept, but the day is not Done.'},
    # ---- Workouts
    {'q': 'Set up: a routine that tells you when to go heavier',
     'a': 'Wellness suggests the next weight once you do every rep on '
          'every set - but only weights you own.',
     'steps': [
         'Workouts > My equipment: type your dumbbells (for example 2 4 6 '
         '8), kettlebells, and your heaviest barbell load. Save.',
         'Workouts > New routine. Give it a name.',
         'Add an exercise, then set Sets, Reps (say 10), a starting Weight '
         'and Rest.',
         'Under "Show it on Today on...", pick its days. Save.',
         'Start it from Today or Workouts. Grey numbers are last time.']},
    {'q': 'Set up: log a workout and its calories',
     'a': 'Log as you go; add calories from your watch at the end.',
     'steps': [
         'Start a routine, or "Start an empty workout" and add exercises.',
         'For each set, adjust the weight or reps and tick it. The rest '
         'timer starts - Skip whenever you are ready.',
         'Tap Finish workout. Only ticked sets count; the others are kept '
         'in case you continue.',
         'On "Nice work.", tap + Add calories and type your watch\'s '
         'number.']},
    # RB08, 22 Dec 2026 - continue, your own exercise, change or remove.
    {'q': 'Can I go back into a workout I finished?',
     'a': 'Yes. On "Nice work." tap Continue this workout. It opens as you '
          'left it, sets you did not tick included, and the clock carries '
          'on from where it stopped - the time in between does not count.'},
    {'q': 'Can I add an exercise that is not in the list, mid-workout?',
     'a': 'Yes. Under "Add an exercise" tap + Your own exercise, fill it in '
          'and Save: it goes straight into the workout, and it is in your '
          'list from then on.'},
    {'q': 'Can I change or remove an exercise in a workout?',
     'a': 'Yes, while the workout is open.',
     'steps': [
         'Change exercise: pick the new one. When both are counted the same '
         'way (kg and reps) you can keep the same sets, kg and reps, or start '
         'fresh from its last time. Tick "Change it in the routine too" to '
         'have it next time as well.',
         'Remove from this workout: its sets in this workout go; other '
         'workouts keep theirs. Tick "Take it out of the routine too" if you '
         'are done with it.',
         'Records are worked out again for the exercise it became.']},
    # ---- Journal, Insights
    {'q': 'How do I get the most out of Insights?',
     'a': 'Insights compares your mood on days you did something with days '
          'you did not, so it needs moods. Add one in the evening check-in '
          'or when you write - most days for a couple of weeks. A finding '
          'appears once there are at least four days on each side and a '
          'real difference. Calories appear once you have typed some in. A '
          'chart with nothing in it yet shows one line saying how to fill '
          'it.'},
    # ---- Cycle
    {'q': 'Set up: the cycle tracker',
     'a': 'Private and locked; off until you turn it on.',
     'steps': [
         'Tap the cog > Your sections and switch on Cycle tracker, then '
         'follow its welcome page.',
         'Log your last period or two - a first guess appears after one '
         'full cycle.',
         'In Cycle settings, under "Right now I am", choose Tracking my '
         'cycle, In perimenopause, Pregnant or On hormonal contraception.',
         'Optional: a day-before reminder, a nudge to log, a daily pill '
         'time. Each only ever says "A Wellness reminder".',
         'Optional: More to log - mood, energy, sleep, sex, discharge or '
         'your own tags.']},
    # ---- When something is not working
    {'q': 'Reminders do not arrive',
     'a': 'Usually the phone, not Wellness.',
     'steps': [
         'In Wellness Settings, check this phone shows under "Phones that '
         'get reminders". If not, tap "Turn on reminders here" again.',
         'Phone Settings > Apps > Chrome > Notifications: allowed.',
         'Phone Settings > Apps > Chrome > Battery: Unrestricted.',
         'Check Do not disturb is off, then tap "Send me a test".']},
    # WL-16, 12 Nov 2026.
    {'q': 'Set up: catch up on days you forgot',
     'a': 'Tick a whole day\'s habits in one place, up to a week back.',
     'steps': [
         'Habits > Catch up - or tap "Catch up" under your habits on Today '
         'when something is left.',
         'The days across the top say how many habits are still unticked. '
         'Tap a day.',
         'Tick each habit you did that day. A tick records your aim.',
         'Different amount? Tap the arrow beside it and type it for that '
         'day.']},
    {'q': 'Does Wellness follow my time zone when I travel?',
     'a': 'Yes. The date, the good-morning greeting and which day a tick '
          'counts for all follow your phone\'s own clock and time zone. '
          'Reminders follow the time zone your phone last showed Wellness, '
          'so an 08:00 reminder comes at 08:00 where you are - open '
          'Wellness once after you land.'},
    {'q': 'Can I turn the sounds off?',
     'a': 'Yes. Tap the cog and untick "Sounds and vibration", then Save. '
          'It covers the soft ding when you tick a habit, the chime when '
          'the whole day is done or you earn a badge, and the short '
          'vibration (Android only). Every Add and Save still shows it was '
          'pressed, and says Saved on the next screen. If your phone is set '
          'to reduce motion, the animations become a simple fade.'},
    {'q': 'Wellness looks out of date after an update',
     'a': 'Your phone keeps a copy so Wellness opens fast and works '
          'offline. Close Wellness fully (swipe it away from recent apps) '
          'and open it again - it fetches the new version. If it still '
          'looks old, pull down on the page to refresh.'},
    {'q': 'The guided voice sounds wrong, or there is no sound',
     'a': 'Check the media volume (not the ringer) is up, and try '
          'earphones. On the Guided page tap Voice and pick another. Still '
          'wrong? See "How do I choose the voice for Guided practices?".'},
    {'q': 'Wellness asks me to sign in again',
     'a': 'It does after 30 days without a visit. Tap "Sign in with '
          'fingerprint" if you set one up - otherwise your password, or '
          '"Forgot your password?" on the login page.'},
    {'q': 'I ticked the wrong day or the wrong habit',
     'a': 'Tap it again to undo - on Today for today, or in "The last seven '
          'days" on the habit for an earlier day. Minutes or count habits: '
          'tap the day, type 0 and Save. A wrong weigh-in: Body > Recent '
          'weigh-ins, then the ×.'},
]

# Every question's topic, in the order the guide shows them.
TOPICS = [
    ('setup', 'Getting set up'),
    ('habits', 'Habits and challenges'),
    ('journal', 'Journal, check-in and Insights'),
    ('calm', 'Calm'),
    ('workouts', 'Workouts'),
    ('body', 'Body'),
    ('cycle', 'Cycle tracker'),
    ('privacy', 'Privacy, badges and emails'),
    ('fix', 'When something is not working'),
]

_TOPIC_WORDS = [
    ('fix', ('do not arrive', 'out of date', 'sounds wrong',
             'sign in again', 'wrong day')),
    ('setup', ('Samsung phone', 'fingerprint', 'reminders on a Samsung',
               'shortcuts', 'put Wellness on my phone', 'hide the parts',
               'keep me logged in', 'How do reminders work',
               'turn the sounds off', 'time zone', 'At home today')),
    ('cycle', ('cycle', 'period', 'PMS', 'pill', 'perimenopause',
               'fertile', 'ovulation', 'track sex')),
    ('calm', ('Calm', 'voice', 'Guided')),
    ('body', ('trend weight', 'weigh in', 'goal weight', 'progress photos')),
    ('workouts', ('weight', 'record', 'calories', 'train', 'routine',
                  'already did',
                  'workout', 'exercise', 'sports and dance')),
    ('journal', ('journal', 'Insights', 'line under the quote')),
    ('privacy', ('see my Wellness', 'badges', 'Monday email',
                 'download everything')),
    ('habits', ('streak', 'Done, Missed', 'missed day', 'established',
                'forgot', 'break from', 'challenge', 'habit',
                'minutes habit')),
]


def topic_of(q):
    """The topic a question belongs to (habits if nothing else fits)."""
    for key, words in _TOPIC_WORDS:
        if any(w.lower() in q.lower() for w in words):
            return key
    return 'habits'


for _h in HOWTO:
    _h.setdefault('topic', topic_of(_h['q']))


def grouped():
    """[(topic name, [questions])] in TOPICS order; set-ups first."""
    out = []
    for key, name in TOPICS:
        qs = [h for h in HOWTO if h['topic'] == key]
        qs.sort(key=lambda h: 0 if h['q'].startswith('Set up:') else 1)
        if qs:
            out.append((name, qs))
    return out
