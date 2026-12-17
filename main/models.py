"""Модели планов, аудиторий и графа навигации МИЭМ."""

from math import hypot

from django.core.exceptions import ValidationError
from django.db import models


class Building(models.TextChoices):
    """Коды корпусов STUDY (учебный) и ADMIN (административный)."""

    STUDY = "study", "Лабораторно-учебный корпус"
    ADMIN = "admin", "Административный корпус"


class Floor(models.Model):
    """План одного этажа в конкретном корпусе.

    :ivar building: Код корпуса.
    :ivar number: Номер этажа, включая подземные этажи.
    :ivar image: Относительный путь к плану в статических файлах.
    :ivar width: Ширина плана в единицах SVG.
    :ivar height: Высота плана в единицах SVG.
    :ivar scale: Стоимость одной единицы длины на плане.
    """

    building = models.CharField(max_length=30, choices=Building.choices)
    number = models.SmallIntegerField()
    image = models.CharField(max_length=120)
    width = models.PositiveIntegerField(default=1280)
    height = models.PositiveIntegerField(default=425)
    scale = models.FloatField(default=1)

    class Meta:
        """Сортировка планов и уникальность этажа внутри корпуса."""

        ordering = ["building", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["building", "number"], name="unique_floor"
            )
        ]

    def clean(self):
        """Проверить геометрию плана.

        :return: None для корректного плана.
        :raises ValidationError: Если размер или масштаб неположителен.
        """
        values = [self.width, self.height, self.scale]
        for value in values:
            if value is None or value <= 0:
                raise ValidationError(
                    "Ширина, высота и масштаб должны быть "
                    "положительными числами."
                )

    def contains(self, x, y):
        """Проверить попадание точки в прямоугольник плана.

        :param x: Горизонтальная координата.
        :param y: Вертикальная координата.
        :return: True для точки внутри плана или на его границе.
        """
        return 0 <= x <= self.width and 0 <= y <= self.height

    def __str__(self):
        """:return: Название корпуса и номер этажа."""
        return f"{self.get_building_display()}, этаж {self.number}"


class NodeKind(models.TextChoices):
    """Назначение вершины: коридор, дверь, лестница, лифт или переход."""

    DOOR = "door", "Дверь"
    CORRIDOR = "corridor", "Коридор"
    STAIRS = "stairs", "Лестница"
    ELEVATOR = "elevator", "Лифт"
    PASSAGE = "passage", "Переход между корпусами"


class Node(models.Model):
    """Вершина графа на плане этажа.

    :ivar floor: План, в системе координат которого задана точка.
    :ivar code: Уникальный в пределах плана код.
    :ivar kind: Назначение вершины из NodeKind.
    :ivar x: Смещение вправо от левого края.
    :ivar y: Смещение вниз от верхнего края.
    """

    floor = models.ForeignKey(Floor, on_delete=models.CASCADE)
    code = models.SlugField(max_length=64)
    kind = models.CharField(max_length=50, choices=NodeKind.choices)
    x = models.FloatField()
    y = models.FloatField()

    class Meta:
        """Запрет повторных кодов внутри одного плана."""

        constraints = [
            models.UniqueConstraint(
                fields=["floor", "code"], name="unique_floor_node"
            )
        ]

    def clean(self):
        """Проверить координаты при наличии этажа.

        :return: None при успешной проверке.
        :raises ValidationError: Если точка за границей плана.
        """
        if self.floor_id is None:
            return
        if self.x is None or self.y is None:
            return
        if not self.floor.contains(self.x, self.y):
            raise ValidationError("Координаты точки должны быть внутри плана.")

    def __str__(self):
        """:return: План и код точки."""
        return f"{self.floor}, {self.code}"


class Room(models.Model):
    """Аудитория с одним или несколькими входами.

    :ivar building: Код корпуса.
    :ivar number: Номер аудитории, допускающий буквы.
    :ivar name: Необязательное название помещения.
    """

    building = models.CharField(max_length=30, choices=Building.choices)
    number = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=120, blank=True)

    def __str__(self):
        """:return: Номер и название корпуса."""
        return f"{self.number}, {self.get_building_display()}"


class Entrance(models.Model):
    """Связь конкретной двери с аудиторией.

    :ivar room: Аудитория, доступная через вход.
    :ivar node: Вершина двери.
    :ivar label: Уточнение входа, например «сверху».
    """

    room = models.ForeignKey(Room, on_delete=models.CASCADE)
    node = models.OneToOneField(Node, on_delete=models.CASCADE)
    label = models.CharField(max_length=50, blank=True)

    @property
    def display_label(self):
        """Возвращает подпись входа в аудиторию."""
        if self.label:
            return f"{self.room.number}, {self.label}"
        return self.room.number

    def clean(self):
        """Сверить тип вершины и корпус двери с аудиторией.

        :return: None при успешной проверке.
        :raises ValidationError: Если дверь или корпус выбраны неверно.
        """
        if self.node_id and self.node.kind != NodeKind.DOOR:
            raise ValidationError("Вход аудитории должен указывать на дверь.")
        if (
            self.room_id
            and self.node_id
            and self.room.building != self.node.floor.building
        ):
            raise ValidationError(
                "Аудитория и вход должны находиться в одном корпусе."
            )

    def __str__(self):
        """:return: Полная подпись выбранного входа."""
        return self.display_label


class EdgeKind(models.TextChoices):
    """Способы перемещения по коридору, лестнице, лифту или переходу."""

    WALK = "walk", "Коридор"
    STAIRS = "stairs", "Лестница"
    ELEVATOR = "elevator", "Лифт"
    PASSAGE = "passage", "Переход между корпусами"


class Edge(models.Model):
    """Ребро графа между двумя вершинами.

    :ivar start: Первая вершина связи.
    :ivar end: Вторая вершина связи.
    :ivar kind: Способ перемещения из EdgeKind.
    :ivar cost: Заданный вес или None для расчёта длины коридора.
    """

    start = models.ForeignKey(
        Node, on_delete=models.CASCADE, related_name="outgoing"
    )
    end = models.ForeignKey(
        Node, on_delete=models.CASCADE, related_name="incoming"
    )
    kind = models.CharField(max_length=40, choices=EdgeKind.choices)
    cost = models.FloatField(null=True, blank=True)

    class Meta:
        """Уникальность типа связи для упорядоченной пары вершин."""

        constraints = [
            models.UniqueConstraint(
                fields=["start", "end", "kind"], name="unique_edge"
            )
        ]

    @property
    def weight(self):
        """:return: Заданный вес или длина отрезка с учётом масштаба."""
        if self.cost is not None:
            return self.cost
        dx = self.start.x - self.end.x
        dy = self.start.y - self.end.y
        return hypot(dx, dy) * self.start.floor.scale

    def clean(self):
        """Проверить допустимость ребра перед сохранением через форму.

        :return: None при корректной связи или незаполненных концах.
        :raises ValidationError: При ошибке веса, типа или положения точек.
        """
        if self.start_id is None or self.end_id is None:
            return
        if self.start_id == self.end_id:
            raise ValidationError("Ребро должно соединять две разные точки.")
        if self.cost is not None and self.cost <= 0:
            raise ValidationError("Проверьте вес ребра.")
        a, b = self.start, self.end
        if self.kind == EdgeKind.WALK:
            if a.floor_id != b.floor_id or (a.x, a.y) == (b.x, b.y):
                raise ValidationError(
                    "Коридор соединяет разные точки одного этажа."
                )
            return
        self.validate_non_corridor_transition(a, b)

    def validate_non_corridor_transition(self, a, b):
        """Сверить этажи, корпуса и типы узлов перехода.

        :param a: Вершина отправления.
        :param b: Вершина прибытия.
        :return: None для разрешённого перехода.
        :raises ValidationError: При несогласованных данных перехода.
        """
        if self.cost is None:
            raise ValidationError("Задайте условный вес перехода.")
        if a.kind != self.kind or b.kind != self.kind:
            raise ValidationError("Типы точек и перехода должны совпадать.")
        same_building = a.floor.building == b.floor.building
        same_level = a.floor.number == b.floor.number
        if self.kind == EdgeKind.PASSAGE:
            if same_building or (a.floor.number, b.floor.number) != (1, 1):
                raise ValidationError(
                    "Переход соединяет первые этажи разных корпусов."
                )
        elif not same_building or same_level or a.floor_id == b.floor_id:
            raise ValidationError(
                "Вертикальный переход соединяет этажи одного корпуса."
            )


class Participant(models.Model):
    """Участник проекта.

    :ivar name: Уникальное имя участника.
    :ivar position: Порядок показа на странице описания.
    """

    name = models.CharField(max_length=100, unique=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        """Сортировка по позиции и имени."""

        ordering = ["position", "name"]

    def __str__(self):
        """:return: Имя участника."""
        return self.name
