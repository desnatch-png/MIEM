from math import hypot
from django.db import models
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError

# объект корпуса
class Building(models.TextChoices):
    STUDY = 'study', 'Лабораторно-учебный корпус'
    ADMIN = 'admin', 'Административный корпус'

class Floor(models.Model):
    building = models.CharField(max_length=30, choices=Building.choices)   # название корпуса
    number = models.SmallIntegerField()                                 # номер этажа
    image = models.CharField(max_length=120, blank=True)                # ссылка на svg-изображение
    width = models.PositiveIntegerField(default=1280)                   # ширина
    height = models.PositiveIntegerField(default=850)                   # высота
    scale = models.FloatField(default=1)                                # коэффициент масштаба

    traced = models.BooleanField(default=False)

    # класс Meta описывает порядок и ограничения базы данных
    class Meta:
        ordering = ['building', 'number']
        constraints = [models.UniqueConstraint(fields=["building", "number"], name="unique_floor")]

    # представление объекта этажа в виде строки "корпус, этаж N"
    def __str__(self):
        return f"{self.get_building_display()}, этаж {self.number}"

# тип точки на карте: коридор, дверь, лестница, лифты, переход между корпусами
class NodeKind(models.TextChoices):
    CORRIDOR = "corridor", "Коридор"
    DOOR = "door", "Дверь аудитории"
    STAIRS = "stairs", "Лестница"
    ELEVATOR = "elevator", "Лифт"
    PASSAGE = "passage", "Переход между корпусами"

# описывает объект точку/вершину графа
class Node(models.Model):
    floor = models.ForeignKey(Floor, on_delete=models.CASCADE)
    code = models.SlugField(max_length=64)
    kind = models.CharField(max_length=10, choices=NodeKind.choices)
    x = models.FloatField()
    y = models.FloatField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["floor", "code"], name="unique_floor_node")]

    def clean(self):
        if self.floor_id and not (0 <= self.x <= self.floor.width and 0 <= self.y <= self.floor.height):
            raise ValidationError("Координаты точки должны быть внутри плана.")

    def __str__(self):
        return f"{self.floor}, {self.code}"

# объект аудитории
class Room(models.Model):
    building = models.CharField(max_length=24, choices=Building.choices)
    number = models.CharField(max_length=24)
    name = models.CharField(max_length=120, blank=True)

    # описывает уникальную пару: корпус + номер аудитории
    class Meta:
        constraints = [models.UniqueConstraint(fields=["building", "number"], name="unique_room_in_building")]

    def __str__(self):
        return f"{self.number}, {self.get_building_display()}"

# Объект входа в аудиторию
class Entrance(models.Model):
    # аудитория
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="entrances")

    # точка двери, означает, что одна точка может быть привязана максимум к одному входу.
    node = models.OneToOneField(Node, on_delete=models.CASCADE)

    # подпись (вход сверху/вход снизу)
    label = models.CharField(max_length=40, blank=True) 

    @property
    def display_label(self):
        parts = [self.room.number, self.room.get_building_display()]
        if self.label:
            parts.append(self.label)
        parts.append(f"{self.node.floor.number}-й этаж")
        return " · ".join(parts)

    def clean(self):
        if self.node_id and self.node.kind != NodeKind.DOOR:
            raise ValidationError("Вход аудитории должен указывать на дверь.")
        if self.room_id and self.node_id and self.room.building != self.node.floor.building:
            raise ValidationError("Аудитория и вход должны находиться в одном корпусе.")

    def __str__(self):
        return self.display_label

# вид перехода
class EdgeKind(models.TextChoices):
    WALK = "walk", "Коридор"
    STAIRS = "stairs", "Лестница"
    ELEVATOR = "elevator", "Лифт"
    PASSAGE = "passage", "Переход между корпусами"

# переход
class Edge(models.Model):
    start = models.ForeignKey(Node, on_delete=models.CASCADE, related_name="outgoing")
    end = models.ForeignKey(Node, on_delete=models.CASCADE, related_name="incoming")
    kind = models.CharField(max_length=8, choices=EdgeKind.choices)
    cost = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.000001)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=["start", "end", "kind"], name="unique_edge")]

    @property
    def weight(self):
        if self.cost is not None:
            return self.cost
        return hypot(self.start.x - self.end.x, self.start.y - self.end.y) * self.start.floor.scale

    def clean(self):
        if not self.start_id or not self.end_id:
            return
        a, b = self.start, self.end
        if a.pk == b.pk:
            raise ValidationError("Ребро должно соединять две разные точки.")
        if self.kind == EdgeKind.WALK:
            if a.floor_id != b.floor_id or (a.x, a.y) == (b.x, b.y):
                raise ValidationError("Коридор соединяет разные точки одного плана.")
            return
        if self.cost is None:
            raise ValidationError("Задайте условный вес перехода.")
        if a.kind != self.kind or b.kind != self.kind:
            raise ValidationError("Типы точек и перехода должны совпадать.")
        if self.kind == EdgeKind.PASSAGE:
            if a.floor.building == b.floor.building or (a.floor.number, b.floor.number) != (1, 1):
                raise ValidationError("Переход соединяет первые этажи разных корпусов.")
        elif a.floor.building != b.floor.building or a.floor_id == b.floor_id:
            raise ValidationError("Вертикальный переход соединяет этажи одного корпуса.")


class Participant(models.Model):
    name = models.CharField(max_length=100, unique=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self):
        return self.name
