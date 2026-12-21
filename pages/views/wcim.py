"""
"What Can I Make?" (WCIM) views.

The WCIM feature lets a user pick anchor ingredients (and optional
extras), then surfaces ranked recipe matches based on their pantry
staples and ingredient families. The matching engine itself lives in
pages/services/wcim.py; this module is the view / HTTP layer.

Functions
---------
- _seed_default_staples          : Helper - bulk-create the default
                                   pantry staples for a user.
- pantry_staples_management      : Manage the user's persistent pantry
                                   staples (add / remove / reset;
                                   auto-seeds defaults on first visit).
- wcim_landing                   : Anchor picker; saves selection to
                                   session.
- wcim_extras                    : "What else do you have?" picker
                                   (suggested extras shortlist).
- wcim_results                   : Tiered, ranked recipe matches for the
                                   chosen anchors + extras.
- wcim_recipe_quick_view         : Recipe detail HTML partial for the
                                   WCIM modal (marks each ingredient
                                   have_exact / have_substitute /
                                   missing).
- ingredient_families_management : CRUD for WCIM ingredient families
                                   (add/remove members, create/update/
                                   delete families, re-seed).
"""

from io import StringIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.management import call_command
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from pages.models import (
    Ingredient,
    IngredientFamily,
    PantryStaple,
    Recipe,
    RecipeIngredient,
)
from pages.services.wcim import (
    ANCHOR_DEFINITIONS,
    DEFAULT_PANTRY_STAPLE_IDS,
    run_match,
    suggest_extras_for_anchors,
)


def _seed_default_staples(user):
    """Create a PantryStaple row for each ID in DEFAULT_PANTRY_STAPLE_IDS.

    Skips IDs that don't resolve to a live Ingredient (defensive against
    deleted ingredients). Returns the number of staples created.
    """
    ingredients = Ingredient.objects.filter(
        ingredient_id__in=DEFAULT_PANTRY_STAPLE_IDS
    )
    staples_to_create = [
        PantryStaple(user=user, ingredient=ing) for ing in ingredients
    ]
    created = PantryStaple.objects.bulk_create(
        staples_to_create, ignore_conflicts=True,
    )
    return len(created)


@login_required
@require_http_methods(["GET", "POST"])
def pantry_staples_management(request):
    """Manage the user's persistent pantry staples list.

    GET: render the page with current staples + a picker for adding more.
         Auto-seeds defaults on first visit (when the user has no staples).
    POST: handle one of three actions via form field 'action':
        - add    + ingredient_id  -> add a single ingredient as a staple
        - remove + staple_id      -> remove a single staple
        - reset                   -> delete all + reseed from defaults
    """
    if request.method == "POST":
        action = request.POST.get("action")

        if action == "add":
            try:
                ing_id = int(request.POST.get("ingredient_id", ""))
                ingredient = Ingredient.objects.get(ingredient_id=ing_id)
                _, created = PantryStaple.objects.get_or_create(
                    user=request.user, ingredient=ingredient,
                )
                if created:
                    messages.success(request, f"Added '{ingredient.name}' to your staples.")
                else:
                    messages.info(request, f"'{ingredient.name}' is already in your staples.")
            except (ValueError, TypeError, Ingredient.DoesNotExist):
                messages.error(request, "Couldn't add that ingredient.")

        elif action == "remove":
            try:
                staple_id = int(request.POST.get("staple_id", ""))
                staple = PantryStaple.objects.get(
                    pk=staple_id, user=request.user,
                )
                name = staple.ingredient.name
                staple.delete()
                messages.success(request, f"Removed '{name}' from your staples.")
            except (ValueError, TypeError, PantryStaple.DoesNotExist):
                messages.error(request, "Couldn't remove that staple.")

        elif action == "reset":
            PantryStaple.objects.filter(user=request.user).delete()
            count = _seed_default_staples(request.user)
            messages.success(request, f"Reset to the default {count} staples.")

        return redirect("pantry_staples_management")

    # === GET ===

    # Auto-seed defaults on first visit
    if not PantryStaple.objects.filter(user=request.user).exists():
        count = _seed_default_staples(request.user)
        if count:
            messages.info(
                request,
                f"Seeded your pantry with {count} default staples. "
                "Add or remove items below to make it your own.",
            )

    # Order by category then name - drives the {% regroup %} in the template
    staples = (PantryStaple.objects
               .filter(user=request.user)
               .select_related("ingredient", "ingredient__category")
               .order_by("ingredient__category__name", "ingredient__name"))

    staple_ids = list(staples.values_list("ingredient_id", flat=True))
    available_ingredients = (Ingredient.objects
                             .exclude(ingredient_id__in=staple_ids)
                             .select_related("category")
                             .order_by("category__name", "name"))

    context = {
        "staples": staples,
        "available_ingredients": available_ingredients,
        "staples_count": staples.count(),
    }
    return render(request, "pantry_staples.html", context)


# ===========================================================================
# RB05, 21 Dec 2026 - What Can I Make? in three guided steps, the same as
# the phone (design canvas, page "What can I make?"; Demetri: "Looks
# perfect"). Before this the computer asked for a kind of dish first and
# then for extras, and the chicken came twice - Demetri: "the user is asked
# to first select if it a protein (and which one), or a desert. Then they
# get to choose chicken again".
#
#   /recipes/wcim/                       step 1 - the main thing (one)
#   /recipes/wcim/?main=chicken          step 2 - which cut (meat and fish)
#   /recipes/wcim/extras/?main=...       step 3 - what else, recipes beside
#   /recipes/wcim/results/?main=...      every recipe, in the three groups
#
# The selection travels in the address (hub/fridge.Pick), so Back, refresh
# and a bookmark all keep it. The engine is the phone's: hub/fridge.py.
# ===========================================================================
WCIM_LAST = "wcim_last"          # session: the last selection, for "Last time"
SIDE_MAX = 4                     # recipes per group beside step 3


def _wcim_dress(res, cap=None):
    """Turn the engine's groups into what the templates show."""
    from hub.recipes import hm, minutes
    out = []
    for key, title, sub, tone in (("now", "Make it now", "nothing missing", "good"),
                                  ("almost", "Almost there", "missing 1\u20132", "warn"),
                                  ("shop", "Worth a shop", "missing 3+", "neutral")):
        rows = []
        for x in res[key][:cap] if cap else res[key]:
            r, miss = x["recipe"], x["missing"]
            rows.append({
                "recipe": r,
                "time": hm(minutes(r)),
                "swap": x["swaps"][0] if x["swaps"] else "",
                "miss": ("You have everything" if not miss else
                         "Missing: " + ", ".join(m.lower() for m in miss[:4])
                         + (" +%d more" % (len(miss) - 4) if len(miss) > 4 else "")),
            })
        out.append({"key": key, "title": title, "sub": sub, "tone": tone,
                    "n": len(res[key]), "rows": rows, "more": len(res[key]) - len(rows)})
    return out


def _wcim_remember(request, pick):
    request.session[WCIM_LAST] = {"q": pick.query(), "words": _wcim_words(pick)}
    # The recipe quick view marks what you have from this list.
    request.session["wcim_extras"] = sorted(pick.main_ids() | set(pick.extras))


def _wcim_words(pick):
    names = [n.lower() for n in Ingredient.objects.filter(ingredient_id__in=pick.extras)
             .order_by("name").values_list("name", flat=True)]
    return ", ".join([pick.words()] + names)


def wcim_landing(request):
    """Step 1, the main thing - and step 2, which cut, once a meat or fish
    is chosen (the address carries main=)."""
    from hub import fridge as F
    pick = F.Pick(request.GET)
    if request.method == "POST":
        main = request.POST.get("main") or ""
        pick = F.Pick({"main": main})
        if not pick.main:
            messages.warning(request, "Pick the main thing first.")
            return redirect("wcim_landing")
        if pick.is_group:
            return redirect(reverse("wcim_landing") + "?" + pick.query())
        return redirect(reverse("wcim_extras") + "?" + pick.query())
    if pick.is_group and request.GET.get("step") != "1":
        cuts = F.cuts(pick.main)
        total = F.main_counts().get(pick.main, 0)
        return render(request, "wcim_cut.html", {
            "pick": pick, "cuts": cuts, "total": total, "noun": pick.label.lower(),
            "steps": 2, "title": "WHICH %s?" % pick.label.upper()})
    return render(request, "wcim_landing.html", {
        "mains": F.mains(), "chosen": pick.main, "steps": 1,
        "last": request.session.get(WCIM_LAST)})


def wcim_extras(request):
    """Step 3 - what else you have, with the recipes beside it updating as
    you tick. ?part=1 answers with the recipes column alone (the ticks
    fetch it); without JavaScript the Update button reloads the page."""
    from hub import fridge as F
    pick = F.Pick(request.GET)
    if not pick.main:
        return redirect("wcim_landing")
    if request.GET.get("cut") == "1" and pick.is_group and not pick.cuts:
        pick.any = True                  # Continue with nothing ticked = any
    res = F.results(request.user, pick)
    groups = _wcim_dress(res, SIDE_MAX)
    _wcim_remember(request, pick)
    ctx = {"pick": pick, "groups": groups, "q": pick.query(),
           "total": sum(g["n"] for g in groups)}
    if request.GET.get("part") == "1":
        return render(request, "wcim_groups.html", ctx)
    offered = F.extras_for(pick, request.user)
    have = set(pick.extras)
    shown = {i.ingredient_id for i in offered}
    added = list(Ingredient.objects.filter(ingredient_id__in=have - shown).order_by("name"))
    ctx.update({
        "offered": offered, "added": added, "have": have, "steps": 3,
        "you_have": pick.words(),
        "change_q": F.Pick({"main": pick.main}).query() if pick.is_group else "step=1",
        "staples": PantryStaple.objects.filter(user=request.user).count(),
    })
    return render(request, "wcim_extras.html", ctx)


def wcim_results(request):
    """Every recipe for the selection, in the three groups."""
    from hub import fridge as F
    pick = F.Pick(request.GET)
    if not pick.main:
        return redirect("wcim_landing")
    res = F.results(request.user, pick)
    groups = _wcim_dress(res)
    _wcim_remember(request, pick)
    return render(request, "wcim_results.html", {
        "pick": pick, "groups": groups, "q": pick.query(), "words": _wcim_words(pick),
        "total": sum(g["n"] for g in groups)})


def wcim_recipe_quick_view(request, recipe_id):
    """Return a recipe detail HTML partial for the WCIM modal.

    Marks each ingredient as have_exact / have_substitute / missing based on
    the user's pantry staples + ticked extras + ingredient family membership.
    """
    recipe = get_object_or_404(
        Recipe.objects.prefetch_related("instructions"),
        recipe_id=recipe_id,
    )

    staple_ids = set(
        PantryStaple.objects.filter(user=request.user)
        .values_list("ingredient_id", flat=True)
    )
    extras = request.session.get("wcim_extras", [])
    available_ids = staple_ids | set(extras)

    # Family info for substitute detection
    available_family_data = list(
        Ingredient.objects
        .filter(ingredient_id__in=available_ids)
        .values("ingredient_id", "name", "family_id")
    )
    available_family_ids = {
        d["family_id"] for d in available_family_data if d["family_id"]
    }
    available_by_family = {}
    for d in available_family_data:
        if d["family_id"]:
            available_by_family.setdefault(d["family_id"], []).append(d["name"])

    recipe_ings = (
        RecipeIngredient.objects
        .filter(recipe=recipe)
        .select_related("ingredient", "ingredient__family", "unit", "preparation")
        .order_by("ingredient_group", "ingredient_order")
    )

    ingredients_data = []
    for ri in recipe_ings:
        if ri.ingredient_id in available_ids:
            status = "have_exact"
            substitute_name = ""
        elif ri.ingredient.family_id and ri.ingredient.family_id in available_family_ids:
            status = "have_substitute"
            subs = available_by_family.get(ri.ingredient.family_id, [])
            substitute_name = subs[0] if subs else ""
        else:
            status = "missing"
            substitute_name = ""

        ingredients_data.append({
            "ri": ri,
            "name": ri.ingredient.name,
            "status": status,
            "substitute_name": substitute_name,
        })

    return render(request, "wcim_recipe_quick_view.html", {
        "recipe": recipe,
        "ingredients_data": ingredients_data,
    })


@login_required
@require_http_methods(["GET", "POST"])
def ingredient_families_management(request):
    """Manage WCIM ingredient families.

    GET: render the page with all families and members.
    POST: handle one of:
        - add_to_family + family_id + ingredient_id
        - remove_from_family + ingredient_id
        - reset_all
    """
    if request.method == "POST":
        action = request.POST.get("action")

        if action == "add_to_family":
            try:
                family_id = int(request.POST.get("family_id", ""))
                ing_id = int(request.POST.get("ingredient_id", ""))
                family = IngredientFamily.objects.get(family_id=family_id)
                ing = Ingredient.objects.get(ingredient_id=ing_id)
                old_family_name = ing.family.name if ing.family else None
                ing.family = family
                ing.save(update_fields=["family"])
                if old_family_name and old_family_name != family.name:
                    messages.success(
                        request,
                        f"Moved '{ing.name}' from '{old_family_name}' to '{family.name}'."
                    )
                else:
                    messages.success(request, f"Added '{ing.name}' to '{family.name}'.")
            except (ValueError, TypeError, IngredientFamily.DoesNotExist, Ingredient.DoesNotExist):
                messages.error(request, "Couldn't add that ingredient.")

        elif action == "remove_from_family":
            try:
                ing_id = int(request.POST.get("ingredient_id", ""))
                ing = Ingredient.objects.get(ingredient_id=ing_id)
                family_name = ing.family.name if ing.family else None
                ing.family = None
                ing.save(update_fields=["family"])
                if family_name:
                    messages.success(request, f"Removed '{ing.name}' from '{family_name}'.")
            except (ValueError, TypeError, Ingredient.DoesNotExist):
                messages.error(request, "Couldn't remove that ingredient.")

        elif action == "create_family":
            name = request.POST.get("name", "").strip()
            description = request.POST.get("description", "").strip()
            if not name:
                messages.error(request, "Family name is required.")
            elif IngredientFamily.objects.filter(name=name).exists():
                messages.warning(request, f"A family called '{name}' already exists.")
            else:
                IngredientFamily.objects.create(name=name, description=description)
                messages.success(request, f"Created family '{name}'.")

        elif action == "update_family":
            try:
                family_id = int(request.POST.get("family_id", ""))
                name = request.POST.get("name", "").strip()
                description = request.POST.get("description", "").strip()
                if not name:
                    messages.error(request, "Family name is required.")
                else:
                    family = IngredientFamily.objects.get(family_id=family_id)
                    conflict = (
                        IngredientFamily.objects
                        .filter(name=name)
                        .exclude(family_id=family_id)
                        .exists()
                    )
                    if conflict:
                        messages.error(request, f"Another family already uses the name '{name}'.")
                    else:
                        family.name = name
                        family.description = description
                        family.save()
                        messages.success(request, f"Updated '{name}'.")
            except (ValueError, TypeError, IngredientFamily.DoesNotExist):
                messages.error(request, "Couldn't update that family.")

        elif action == "delete_family":
            try:
                family_id = int(request.POST.get("family_id", ""))
                family = IngredientFamily.objects.get(family_id=family_id)
                name = family.name
                member_count = family.members.count()
                family.delete()  # SET_NULL cascades - members keep, lose family FK
                if member_count:
                    s = "" if member_count == 1 else "s"
                    messages.success(
                        request,
                        f"Deleted '{name}'. {member_count} ingredient{s} now unassigned."
                    )
                else:
                    messages.success(request, f"Deleted '{name}'.")
            except (ValueError, TypeError, IngredientFamily.DoesNotExist):
                messages.error(request, "Couldn't delete that family.")

        elif action == "reset_all":
            out = StringIO()
            try:
                call_command("seed_ingredient_families", stdout=out)
                messages.success(request, "Re-seeded families from defaults.")
            except Exception as e:
                messages.error(request, f"Reset failed: {e}")

        return redirect("ingredient_families_management")

    # GET
    families = (
        IngredientFamily.objects
        .prefetch_related("members")
        .order_by("name")
    )

    all_ingredients = (
        Ingredient.objects
        .select_related("family")
        .order_by("name")
    )

    total_with_family = Ingredient.objects.filter(family__isnull=False).count()

    context = {
        "families": families,
        "all_ingredients": all_ingredients,
        "total_families": families.count(),
        "total_with_family": total_with_family,
    }
    return render(request, "ingredient_families.html", context)