def update_client_status(index: int, status: str) -> str:
    valid_statuses = ["Обратился", "Обсудили", "Согласовали", "В работе", "Сдан", "Оплачено"]
    data = _load()
    if 0 <= index < len(data["clients"]):
        if status not in valid_statuses:
            return f"Неизвестный статус. Допустимые: {', '.join(valid_statuses)}"
        old_status = data["clients"][index]["status"]
        data["clients"][index]["status"] = status
        data["clients"][index]["history"].append({
            "from": old_status,
            "to": status,
            "date": datetime.now().isoformat()
        })
        _save(data)
        return f"Статус клиента {data['clients'][index]['name']}: {old_status} → {status}"
    return "Клиент с таким номером не найден."


def delete_client(index: int) -> str:
    data = _load()
    if 0 <= index < len(data["clients"]):
        removed = data["clients"].pop(index)
        _save(data)
        return f"Удалён клиент: {removed['name']}"
    return "Клиент с таким номером не найден."


# ── Проекты ─────────────────────────────────────────────

def get_projects() -> list:
    data = _load()
    return data["projects"]


def add_project(name: str, deadline: str = None) -> str:
    data = _load()
    project = {
        "name": name,
        "progress": 0,
        "status": "pending",
        "deadline": deadline,
        "started": None
    }
    data["projects"].append(project)
    _save(data)
    return f"Проект добавлен: {name}"


def update_project_progress(index: int, progress: int) -> str:
    data = _load()
    if 0 <= index < len(data["projects"]):
        data["projects"][index]["progress"] = min(100, max(0, progress))
        if progress >= 100:
            data["projects"][index]["status"] = "done"
        elif progress > 0:
            data["projects"][index]["status"] = "in_progress"
            if not data["projects"][index].get("started"):
                data["projects"][index]["started"] = date.today().isoformat()
        _save(data)
        p = data["projects"][index]
        return f"{p['name']}: {p['progress']}%"
    return "Проект с таким номером не найден."


def set_project_deadline(index: int, deadline: str) -> str:
    data = _load()
    if 0 <= index < len(data["projects"]):
        data["projects"][index]["deadline"] = deadline
        _save(data)
        p = data["projects"][index]
        return f"{p['name']}: дедлайн {deadline}"
    return "Проект с таким номером не найден."


def delete_project(index: int) -> str:
    data = _load()
    if 0 <= index < len(data["projects"]):
        removed = data["projects"].pop(index)
        _save(data)
        return f"Удалён проект: {removed['name']}"