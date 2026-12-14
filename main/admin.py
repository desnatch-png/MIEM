from django.contrib import admin
from .models import Edge, Entrance, Floor, Node, Participant, Room


class EntranceInline(admin.TabularInline):
    model = Entrance
    extra = 0
    autocomplete_fields = ["node"]


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ["number", "building", "name"]
    list_filter = ["building"]
    search_fields = ["number", "name"]
    inlines = [EntranceInline]


@admin.register(Node)
class NodeAdmin(admin.ModelAdmin):
    list_display = ["code", "floor", "kind", "x", "y"]
    list_filter = ["floor", "kind"]
    search_fields = ["code"]


@admin.register(Edge)
class EdgeAdmin(admin.ModelAdmin):
    list_display = ["start", "end", "kind", "cost"]
    list_filter = ["kind"]
    autocomplete_fields = ["start", "end"]


admin.site.register(Floor)
<<<<<<< Updated upstream
admin.site.register(Participant)
=======
admin.site.register(Participant)
>>>>>>> Stashed changes
