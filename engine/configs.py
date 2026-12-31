"""Configurations : plusieurs variantes d'une même pièce (cotes, fonctions
désactivées, variables des équations), dont une est active.

Une configuration est un relevé de l'état : la valeur de chaque cote
modifiable (celles sans équation), l'état désactivé de chaque fonction et
la valeur de chaque variable. Une cote est une propriété FreeCAD
(``prop:Pad.Length``) ou un réglage rangé ailleurs (``set:Plan.offset``,
``set:Congé.radii.e3.radius`` ; driven.py). Passer à une autre configuration enregistre
d'abord l'état courant dans la configuration active, puis applique
l'autre : ce qu'on modifie pendant qu'une configuration est active lui
appartient. Une fonction ajoutée plus tard existe dans toutes, telle
qu'elle est jusqu'à ce qu'une configuration l'enregistre.

Rangées en JSON sur le premier corps (``FreeSolidConfigs``). Les imports
FreeCAD restent dans les méthodes ; ``clean_config_name`` et
``apply_order`` sont testées en CI.
"""

import json

from engine.driven import WANTED_PROP, complete, is_quiet


def clean_config_name(name):
    """Nom de configuration nettoyé (1 à 40 caractères), ou None."""
    text = str(name or "").strip()[:40]
    return text or None


def split_key(key):
    """``prop:Pad.Length`` -> ``("prop", "Pad", "Length")`` ; le chemin
    d'un réglage peut porter des points."""
    kind, rest = key.split(":", 1)
    name, path = rest.split(".", 1)
    return kind, name, path


def renamed_keys(snapshot, old, new, paths):
    """Le relevé quand les réglages de ``old`` passent à ``new`` ;
    ``paths`` : ancien chemin -> nouveau, None s'il n'existe plus."""
    out = {}
    for key, value in snapshot.items():
        if key == "suppressed:" + old:
            key = "suppressed:" + new
        elif key.startswith(("prop:" + old + ".", "set:" + old + ".")):
            kind, _, path = split_key(key)
            to = paths.get(path, path)
            if to is None:
                continue
            key = "{}:{}.{}".format("set" if path in paths else kind, new, to)
        out[key] = value
    return out


def apply_order(snapshot):
    """Clés du relevé dans l'ordre d'application : les variables d'abord
    (les cotes calculées en dépendent), puis les cotes, puis les états
    désactivés."""
    variables = sorted(k for k in snapshot if k.startswith("var:"))
    values = sorted(k for k in snapshot if k.startswith(("prop:", "set:")))
    flags = sorted(k for k in snapshot if k.startswith("suppressed:"))
    return variables + values + flags


class ConfigsMixin:
    """Ops : list_configurations, add_configuration, activate_configuration,
    rename_configuration, delete_configuration."""

    def _config_holder(self):
        from engine.kernel import KernelError
        doc = self._require_doc()
        for obj in doc.Objects:
            if (obj.TypeId == "PartDesign::Body"
                    and not self._is_internal_tool(obj)):
                return obj
        raise KernelError("les configurations demandent une pièce")

    def _config_data(self):
        raw = getattr(self._config_holder(), "FreeSolidConfigs", "") or ""
        try:
            data = json.loads(raw) if raw else {}
        except ValueError:
            data = {}
        return {"active": data.get("active"),
                "configs": dict(data.get("configs") or {}),
                "order": list(data.get("order") or [])}

    def _store_configs(self, data):
        holder = self._config_holder()
        if "FreeSolidConfigs" not in holder.PropertiesList:
            holder.addProperty("App::PropertyString", "FreeSolidConfigs",
                               "FreeSolid")
            holder.setEditorMode("FreeSolidConfigs", 2)
        holder.FreeSolidConfigs = json.dumps(data)

    def _rename_config_settings(self, old, new, paths):
        """``_rename_settings`` (driven.py), dans les relevés."""
        if not any(getattr(o, "FreeSolidConfigs", "")
                   for o in self._require_doc().Objects):
            return
        data = self._config_data()
        data["configs"] = {name: renamed_keys(snap, old, new, paths)
                           for name, snap in data["configs"].items()}
        self._store_configs(data)

    def _snapshot(self):
        """Relevé de l'état courant (voir le docstring du module)."""
        from engine.vocab import param_key_for, param_prop_for, type_key_for
        doc = self._require_doc()
        # Une configuration nomme un élément (l'arête 3 d'un congé) : les
        # autres le relèvent aussi, à la valeur commune.
        named = {}
        for config in self._config_data()["configs"].values():
            for key in config:
                if key.startswith("set:"):
                    _, name, path = split_key(key)
                    named.setdefault(name, set()).add(path)
        snap = {}
        for obj in doc.Objects:
            if not self._is_configurable(obj):
                continue
            table = self._setting_table(obj)
            settings = self._setting_numbers(obj, named.get(obj.Name, ()))
            # Ce qu'elle attend encore, désactivée ou sous la barre.
            settings.update(self._setting_table(obj, WANTED_PROP))
            exprs = dict(obj.ExpressionEngine or [])
            type_key = type_key_for(obj.TypeId)
            for path, value in settings.items():
                if (path not in table
                        and param_prop_for(type_key, path) not in exprs):
                    snap["set:%s.%s" % (obj.Name, path)] = float(value)
            for prop in self._editable_props(obj):
                if (prop not in self._EDITABLE_PROPS
                        or prop not in obj.PropertiesList or prop in exprs
                        or param_key_for(type_key, prop) in settings
                        or param_key_for(type_key, prop) in table):
                    continue
                value = getattr(obj, prop)
                value = getattr(value, "Value", value)
                if isinstance(value, (int, float)) and not isinstance(
                        value, bool):
                    snap["prop:%s.%s" % (obj.Name, prop)] = float(value)
            if "Suppressed" in obj.PropertiesList:
                snap["suppressed:" + obj.Name] = self._is_disabled(obj)
        for var in self.list_variables()["variables"]:
            snap["var:" + var["name"]] = float(var["value"])
        return snap

    def _config_snapshots(self, data):
        """Les relevés de toutes les configurations, comme elles
        s'appliqueraient : l'état courant pour l'active, et pour les autres
        ses valeurs là où elles n'ont encore rien relevé (une fonction
        ajoutée après elles)."""
        now = self._snapshot()
        configs = dict(data["configs"])
        if data["active"] in configs:
            configs[data["active"]] = now
        return {name: {**{key: value for key, value in now.items()
                          if key not in snap},
                       **complete(snap, configs.values())}
                for name, snap in configs.items()}

    def _apply_snapshot(self, snap):
        from engine.vocab import param_key_for, type_key_for
        doc = self._require_doc()
        varset = self._varset()
        snap = complete(snap, self._config_data()["configs"].values())
        wanted = {}
        for key in apply_order(snap):
            value = snap[key]
            if key.startswith("var:"):
                name = key[4:]
                if varset is not None and name in varset.PropertiesList:
                    setattr(varset, name, float(value))
                continue
            if key.startswith("suppressed:"):
                obj = doc.getObject(key[len("suppressed:"):])
                if obj is not None and "Suppressed" in obj.PropertiesList:
                    if self._lost_all(obj):
                        # Traversé faute d'arêtes : le calcul en rejuge.
                        obj.FreeSolidLostAll = False
                    obj.Suppressed = bool(value)
                continue
            kind, name, prop = split_key(key)
            obj = doc.getObject(name)
            if obj is None:
                continue
            param = (prop if kind == "set"
                     else param_key_for(type_key_for(obj.TypeId), prop))
            if kind == "set" or param in self._settings(obj)[2]:
                # Posé par le code de la fonction, à la reconstruction ;
                # un relevé d'avant nommait l'épaisseur d'une paroi mince
                # par sa propriété.
                wanted.setdefault(name, {})[param] = float(value)
                continue
            if (prop not in obj.PropertiesList
                    or prop not in self._editable_props(obj)
                    or prop in dict(obj.ExpressionEngine or [])):
                continue
            current = getattr(obj, prop)
            if isinstance(current, int) and not isinstance(current, bool):
                setattr(obj, prop, int(round(value)))
            else:
                setattr(obj, prop, float(value))
        for obj in doc.Objects:
            if obj.Name in wanted or getattr(obj, WANTED_PROP, ""):
                self._store_settings(obj, wanted.get(obj.Name, {}),
                                     WANTED_PROP)

    def list_configurations(self):
        data = self._config_data()
        return {"active": data["active"], "names": data["order"]}

    def add_configuration(self, name):
        """Nouvelle configuration, relevée sur l'état courant ; elle devient
        active (l'état courant reste aussi celui de l'ancienne active)."""
        from engine.kernel import KernelError
        clean = clean_config_name(name)
        if clean is None:
            raise KernelError("donnez un nom à la configuration")
        data = self._config_data()
        if clean in data["configs"]:
            raise KernelError("la configuration « {} » existe déjà".format(
                clean))
        snap = self._snapshot()
        if data["active"] in data["configs"]:
            data["configs"][data["active"]] = snap
        data["configs"][clean] = snap
        data["order"].append(clean)
        data["active"] = clean
        self._store_configs(data)
        return self._current_tree()

    def activate_configuration(self, name):
        """Passe à la configuration ``name`` : l'état courant est d'abord
        enregistré dans la configuration active."""
        from engine.kernel import KernelError
        data = self._config_data()
        if name not in data["configs"]:
            raise KernelError("configuration inconnue : {}".format(name))
        if data["active"] in data["configs"]:
            data["configs"][data["active"]] = self._snapshot()
        data["active"] = name
        self._store_configs(data)
        self._apply_snapshot(data["configs"][name])
        try:
            self._recompute()
        except KernelError:
            pass  # les erreurs restent visibles dans l'arbre
        return self._current_tree()

    def rename_configuration(self, name, new_name):
        from engine.kernel import KernelError
        clean = clean_config_name(new_name)
        data = self._config_data()
        if name not in data["configs"] or clean is None:
            raise KernelError("configuration inconnue : {}".format(name))
        if clean != name and clean in data["configs"]:
            raise KernelError("la configuration « {} » existe déjà".format(
                clean))
        data["configs"][clean] = data["configs"].pop(name)
        data["order"] = [clean if n == name else n for n in data["order"]]
        if data["active"] == name:
            data["active"] = clean
        self._store_configs(data)
        return self._current_tree()

    def configuration_table(self):
        """Tableau des cotes par configuration : une ligne par cote
        relevée (et par variable), une valeur par configuration. L'état
        courant compte pour la configuration active.

        Une cote se nomme par sa clé neutre : ``key`` vaut
        ``prop:Pad.length`` (le relevé enregistré garde ``prop:Pad.Length``),
        ``param`` la clé seule, ``type_key`` le genre de l'objet. ``prop``
        reste pendant la transition."""
        from engine.vocab import param_key_for, type_key_for
        doc = self._require_doc()
        data = self._config_data()
        configs = self._config_snapshots(data)
        keys = []
        for name in data["order"]:
            for key in configs[name]:
                if not key.startswith("suppressed:") and key not in keys:
                    keys.append(key)
        rows = []
        for key in keys:
            prop = param = type_key = None
            shown = key
            if key.startswith("var:"):
                label = key[4:]
            else:
                kind, obj_name, prop = split_key(key)
                obj = doc.getObject(obj_name)
                if obj is None:
                    continue
                label = obj.Label
                type_key = self._row_type_key(obj)
                param = prop
                if kind == "prop":
                    if prop not in self._editable_props(obj):
                        continue  # la taille d'affichage d'un plan
                    param = param_key_for(type_key, prop) or prop
                elif all(is_quiet((self._setting_kind(obj) or ("",))[0],
                                  prop, configs[n].get(key, 0.0))
                         for n in data["order"]):
                    continue
                shown = "%s:%s.%s" % (kind, obj_name, param)
            rows.append({"key": shown, "label": label, "param": param,
                         "type_key": type_key, "prop": prop,
                         "values": {n: configs[n].get(key)
                                    for n in data["order"]}})
        return {"names": data["order"], "active": data["active"],
                "rows": rows}

    def set_configuration_values(self, values):
        """Modifie le tableau : ``values`` = {configuration: {clé: valeur}}.
        La configuration active est appliquée tout de suite."""
        from engine.kernel import KernelError
        data = self._config_data()
        if data["active"] in data["configs"]:
            data["configs"][data["active"]] = self._snapshot()
        known = self._config_snapshots(data)
        for name, changes in (values or {}).items():
            if name not in data["configs"]:
                raise KernelError("configuration inconnue : {}".format(name))
            for key, value in (changes or {}).items():
                stored = self._stored_config_key(key)
                if stored not in known[name]:
                    raise KernelError("cote inconnue : {}".format(key))
                data["configs"][name][stored] = float(value)
        self._store_configs(data)
        if data["active"] in data["configs"]:
            self._apply_snapshot(data["configs"][data["active"]])
            self._recompute()
        return self._current_tree()

    def _row_type_key(self, obj):
        """Le genre que l'arbre montre : un congé à plusieurs rayons est un
        congé, une coque à plusieurs épaisseurs une coque."""
        from engine.vocab import type_key_for
        shown = ("PartDesign::Fillet" if self._is_multi_fillet(obj)
                 else "PartDesign::Thickness" if self._is_multi_shell(obj)
                 else obj.TypeId)
        return type_key_for(shown)

    def _stored_config_key(self, key):
        """Clé du relevé enregistré derrière une clé du tableau :
        ``prop:Pad.length`` -> ``prop:Pad.Length``. Une clé déjà au format
        du relevé (variable, ou nom de propriété FreeCAD pendant la
        transition) passe telle quelle."""
        from engine.vocab import param_prop_for, type_key_for
        key = str(key)
        if not key.startswith("prop:") or "." not in key:
            return key
        obj_name, param = key[len("prop:"):].rsplit(".", 1)
        obj = self._require_doc().getObject(obj_name)
        if obj is None:
            return key
        prop = param_prop_for(type_key_for(obj.TypeId), param)
        return "prop:%s.%s" % (obj_name, prop) if prop else key

    def delete_configuration(self, name):
        """Retire une configuration ; la pièce garde son état courant."""
        from engine.kernel import KernelError
        data = self._config_data()
        if name not in data["configs"]:
            raise KernelError("configuration inconnue : {}".format(name))
        del data["configs"][name]
        data["order"] = [n for n in data["order"] if n != name]
        if data["active"] == name:
            # Aucune active : le prochain changement n'écrase personne.
            data["active"] = None
        self._store_configs(data)
        return self._current_tree()
