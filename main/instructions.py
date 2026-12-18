"""Generate navigation instructions from the result of find_route
without searching the graph again.
"""

from math import atan2, degrees, isfinite


def validate_route(route):
    """Check that the route is valid and connected in either direction.

    :param route: A dictionary returned by find_route.
    :return: The nodes and edges in route order.
    :raises ValueError: If the route is empty, disconnected or invalid.
    """
    if not isinstance(route, dict):
        raise ValueError("Маршрут не найден.")
    nodes = route.get("nodes")
    edges = route.get("edges")
    if not nodes or edges is None or len(edges) != len(nodes) - 1:
        raise ValueError("Проверьте число вершин и рёбер.")
    validate_entrance(route.get("start_entrance"), nodes[0])
    validate_entrance(route.get("end_entrance"), nodes[-1])
    for node in nodes:
        if not isfinite(node.x) or not isfinite(node.y):
            raise ValueError("На карте есть точка без корректных координат.")
    for a, b, edge in zip(nodes, nodes[1:], edges):
        if {a.pk, b.pk} != {edge.start_id, edge.end_id}:
            raise ValueError("Ребро не соединяет соседние точки пути.")
        if edge.kind == "walk":
            if a.floor_id != b.floor_id:
                raise ValueError("Коридор не может соединять разные карты.")
        elif edge.kind == "passage":
            if a.floor.building == b.floor.building:
                raise ValueError("Переход должен соединять разные корпуса.")
            if a.floor.number != 1 or b.floor.number != 1:
                raise ValueError("Переход доступен только на первом этаже.")
        elif edge.kind in ("stairs", "elevator"):
            if a.floor.building != b.floor.building:
                raise ValueError("Нельзя сменить корпус при подъёме.")
            if a.floor.number == b.floor.number:
                raise ValueError("У перехода совпали этажи.")
        else:
            raise ValueError("Неизвестный тип ребра.")
    return nodes, edges


def validate_entrance(entry, node):
    """Check if the room entrance matches the correct door.

    :param entry: The room entrance or None.
    :param node: The first or last node of the route.
    :return: None if the data is valid or no entrance is given.
    :raises ValueError: If the door, building or room number is invalid.
    """
    if entry is None:
        return
    if entry.node_id != node.pk:
        raise ValueError("Выбранный вход не совпал с точкой маршрута.")
    if node.kind != "door":
        raise ValueError("Вход должен указывать на дверь.")
    if entry.room.building != node.floor.building:
        raise ValueError("Аудитория и дверь находятся в разных корпусах.")
    if not entry.room.number.strip():
        raise ValueError("Для аудитории не задан номер.")


def turn_text(a, b, c):
    """Find the turn direction in SVG, where the Y-axis points down.

    :param a: Coordinates before the turn.
    :param b: Coordinates of the turning point.
    :param c: Coordinates after the turn.
    :return: A turn instruction or an empty string
             if the path is almost straight.
    """
    dx, dy = b[0] - a[0], b[1] - a[1]
    ex, ey = c[0] - b[0], c[1] - b[1]
    cross = dx * ey - dy * ex
    dot = dx * ex + dy * ey
    angle = degrees(atan2(cross, dot))
    if abs(angle) < 15:
        return ""
    if abs(angle) >= 165:
        return "Развернитесь."
    if angle > 0:
        return "Поверните направо."
    return "Поверните налево."


def describe_walk(nodes):
    """Составить команды движения по одной карте.

    :param nodes: Вершины пешеходного участка в порядке движения.
    :return: Список строк без команд для неподвижных точек.
    """
    points = []
    for node in nodes:
        point = (node.x, node.y)
        if not points or point != points[-1]:
            points.append(point)
    if len(points) < 2:
        return []
    texts = ["Следуйте по линии на карте."]
    for index in range(1, len(points) - 1):
        a, b, c = points[index - 1:index + 2]
        command = turn_text(a, b, c)
        if command:
            texts.append(command)
    return texts


def sections(nodes, edges):
    """Сгруппировать коридоры, поездки на лифте и лестничные пролёты.

    :param nodes: Проверенные вершины маршрута.
    :param edges: Рёбра между соседними вершинами.
    :yields: Тип перемещения и вершины участка вместе с концами.
    """
    start = 0
    while start < len(edges):
        kind = edges[start].kind
        end = start + 1
        while end < len(edges) and edges[end].kind == kind:
            if kind == "passage":
                break
            if kind != "walk":
                previous = nodes[end - 1].floor.number
                current = nodes[end].floor.number
                following = nodes[end + 1].floor.number
                if (current - previous) * (following - current) < 0:
                    break
            end += 1
        yield kind, nodes[start:end + 1]
        start = end


def transition_text(kind, first, last):
    """Описать переход между двумя картами.

    :param kind: Тип ребра из Edge.kind.
    :param first: Этаж отправления.
    :param last: Этаж назначения.
    :return: Одна инструкция на весь переход.
    :raises ValueError: Если способ перехода неизвестен.
    """
    if kind == "passage":
        name = last.get_building_display()
        return f"Перейдите в {name}."
    if kind == "elevator":
        way = "на лифте"
    elif kind == "stairs":
        way = "по лестнице"
    else:
        raise ValueError("Неизвестный способ перехода.")
    verb = "Поднимитесь" if last.number > first.number else "Спуститесь"
    return f"{verb} {way} на этаж {last.number}."


def entrance_name(entrance):
    """Подписать выбранный вход.

    :param entrance: Объект Entrance либо None для маршрута между узлами.
    :return: Номер аудитории с уточнением входа или пустая строка.
    """
    if entrance is None:
        return ""
    number = entrance.room.number
    label = entrance.label.strip()
    if label:
        return f"{number} ({label})"
    return number


def generate_instructions(route):
    """Собрать команды по словарю, который вернула функция find_route.

    :param route: Словарь с nodes, edges и необязательными входами.
    :return: Список строк от начала маршрута до места назначения.
    :raises ValueError: Если маршрут отсутствует или некорректен.
    """
    nodes, edges = validate_route(route)
    start = entrance_name(route.get("start_entrance"))
    end = entrance_name(route.get("end_entrance"))
    if not edges:
        return ["Вы уже на месте."]
    first = nodes[0].floor
    texts = [f"{first.get_building_display()}, этаж {first.number}."]
    if start:
        texts.append(f"Выйдите из аудитории {start}.")
    for kind, part in sections(nodes, edges):
        if kind == "walk":
            texts.extend(describe_walk(part))
        else:
            first_floor = part[0].floor
            last_floor = part[-1].floor
            texts.append(transition_text(kind, first_floor, last_floor))
    if end:
        texts.append(f"Вы у входа в аудиторию {end}.")
    else:
        texts.append("Вы на месте.")
    return texts