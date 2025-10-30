import csv

class Node:
    def __init__(self, is_leaf):
        self.is_leaf = is_leaf
        self.keys = []
        self.values = [] if is_leaf else None
        self.children = [] if not is_leaf else None
        self.next_leaf = None
        self.prev_leaf = None

class BPlusTree:
    def __init__(self):
        self.order = 4
        self.root = Node(is_leaf=True)

    def insert(self, key, value):
        if len(self.root.keys) >= self.order:
            new_root = Node(is_leaf=False)
            new_root.children.append(self.root)
            self.split_child(new_root, 0)
            self.root = new_root
        self.insertNijePrazan(self.root, key, value)

    def insertNijePrazan(self, node, key, value):
        if node.is_leaf:
            i = 0
            #moja logika, ubacuje se na mjesto gdje treba sortirano ako nema key dodajemo novi i svakako dodajemo value (tuple ako se brise)
            while i < len(node.keys) and node.keys[i] < key:
                i += 1
            if i < len(node.keys) and node.keys[i] == key:
                if isinstance(value, list):
                    #mislim da ovde nikad ne ulazi ali moze da se doda, da se ubacuje kao lista ako budem bachovao kod brisanja
                    node.values[i].extend(value)
                    print("usao")
                else:
                    node.values[i].append(value)
            else:
                node.keys.insert(i, key)
                if isinstance(value, list):
                    # i ovde
                    node.values.insert(i, value)
                else:
                    node.values.insert(i, [value])
        else:
            i = 0
            while i < len(node.keys) and key >= node.keys[i]:
                i = i + 1
            if len(node.children[i].keys) >= self.order:
                self.split_child(node, i)
                if key >= node.keys[i]:
                    i = i + 1
            self.insertNijePrazan(node.children[i], key, value)

    def split_child(self, parent, index):
        order = self.order
        child = parent.children[index]
        new_node = Node(is_leaf=child.is_leaf)
        mid = order // 2
        parent.keys.insert(index, child.keys[mid])
        new_node.keys = child.keys[mid + (0 if child.is_leaf else 1):]
        child.keys = child.keys[:mid]
        if child.is_leaf:
            new_node.values = child.values[mid:]
            child.values = child.values[:mid]
            new_node.next_leaf = child.next_leaf
            new_node.prev_leaf = child
            if child.next_leaf:
                child.next_leaf.prev_leaf = new_node
            child.next_leaf = new_node
        else:
            new_node.children = child.children[mid + 1:]
            child.children = child.children[:mid + 1]
        parent.children.insert(index + 1, new_node)

    def get(self, key):
        node = self.root
        while not node.is_leaf:
            i = 0
            while i < len(node.keys) and key >= node.keys[i]:
                i = i + 1
            node = node.children[i]
        for i in range(len(node.keys)):
            if node.keys[i] == key:
                return node.values[i]
        return None

    def items(self):
        result = []
        node = self.root
        while not node.is_leaf:
            node = node.children[0]
        while node:
            for i in range(len(node.keys)):
                result.append((node.keys[i], node.values[i]))
            node = node.next_leaf
        return result

class Index:
    def __init__(self, col_type):
        self.levels = [BPlusTree(), BPlusTree(), BPlusTree()]
        self.capacities = [1000, 3000, 9000]
        self.col_type = col_type

    def add(self, value, id_entry):
        if self.col_type == 'int':
            if value == '':
                value = 0
            else:
                value = int(value)
        self.levels[0].insert(value, id_entry)
        self.provjeriSpajanje(0)

    def get_ids(self, value):
        if self.col_type == 'int':
            value = 0 if value == '' else int(value)
        seen = {}
        for level in reversed(self.levels):
            id_list = level.get(value)
            if not id_list:
                continue
            for item in id_list:
                if isinstance(item, tuple):
                    id, status = item[0], "TOMBSTONE"
                else:
                    id, status = item, "bilosta" #VALID

                seen[id] = status

        return [id_ for id_, st in seen.items() if st != "TOMBSTONE"]

    def size(self, level_idx):
        total = 0
        for key, values in self.levels[level_idx].items():
            total += len(values)  # promjenio sam da se broje sve, tj zbira se duzina values za svaki kljuc u stablu
        return total

    def provjeriSpajanje(self, level_idx):
        if level_idx >= len(self.levels) - 1:
            return
        if self.size(level_idx) > self.capacities[level_idx]:
            print("Imam trenutno nivo(" + str(level_idx) + ") " + str(self.size(level_idx)) + " radim merge") # uvijek se merge desava u isto vrijeme za sve indexee! nije bitno koji
            self.merge(level_idx, level_idx + 1)
            self.levels[level_idx] = BPlusTree()

    def merge(self, from_idx, to_idx):
        new_tree = BPlusTree()
        all_items = {}

        for level in [self.levels[to_idx], self.levels[from_idx]]:  # prvo stariiji da bi mogao samo da gazim vr
            for key, values in level.items():
                if key not in all_items:
                    all_items[key] = []
                all_items[key].extend(values)

        for key in sorted(all_items): #ovde takodje smijem da gazim jer znam da mi je sve novija i novija info
            seen_ids = {}
            for item in all_items[key]:
                if isinstance(item, tuple) and item[1] == "TOMBSTONE":
                    id = item[0]

                    if id in seen_ids:
                        del seen_ids[id]
                    else :
                        #ovde mora da se propagria tombstoen ako nemam na tom nivou prije njega id zato jer mozda postoji i nnivou ispod
                        seen_ids[id] = (id, "TOMBSTONE")
                    continue
                else:
                    id = item if not isinstance(item, tuple) else item[0]
                    seen_ids[id] = item

            for item in seen_ids.values():
                new_tree.insert(key, item)

        self.levels[to_idx] = new_tree
        self.provjeriSpajanje(to_idx)

class Main:
    def __init__(self, schema_file):
        self.table = []
        self.indexes = {}
        self.col_types = {}
        self.row_map = {}
        self.indexed_cols = []
        self.next_id = 1
        self.parsiraj(schema_file)

    def parsiraj(self, parse):
        schema_str = parse
        cols = schema_str.split(',')
        for col in cols:
            parts = col.strip().split('-')
            name = parts[0]
            type = parts[1] #mora da se navede tip
            is_index = False
            if len(parts) > 2:
                is_index = True if parts[2] == "index" else False
            self.col_types[name] = type
            if is_index:
                self.indexed_cols.append(name)
                self.indexes[name] = Index(col_type=type)

    def ucitajFajl(self, data_file):
        file = open(data_file, 'r')
        reader = csv.DictReader(file)
        for row in reader:
            self.dodaj(row)
        file.close()

    def dodaj(self, row_dict):
        row = {'ID': self.next_id}
        
        for col in row_dict:
            if col in self.col_types:
                value = row_dict[col]
                if self.col_types[col] == 'int':
                    row[col] = int(value) if value != '' else 0
                elif self.col_types[col] == 'float':
                    row[col] = float(value) if value != '' else 0.0
                else:
                    row[col] = value

        self.table.append(row)
        self.row_map[self.next_id] = row

        for col in self.indexed_cols:
            value = row.get(col)
            if value is not None:
                self.indexes[col].add(value, self.next_id)

        self.next_id = self.next_id + 1

    def obrisi(self, id):
        row = self.row_map.get(id)
        if row:
            self.table.remove(row)
            for col in self.indexed_cols:
                value = row.get(col)
                if value is not None:
                        self.indexes[col].add(value, (id, "TOMBSTONE"))

            del self.row_map[id]

    def parsirajUslov(self, where_str):
        where_str = where_str.replace(" ", "")
        parts = where_str.replace("AND", ";AND;").replace("OR", ";OR;").split(";")

        conditions = []
        operators = []

        for part in parts:
            if part == "AND" or part == "OR":
                operators.append(part)
            elif "==" in part:
                col, val = part.split("==")
                if val.startswith("'") and val.endswith("'"):
                    val = val[1:-1]
                elif val.isdigit():
                    val = int(val)
                conditions.append((col, val))

        return conditions, operators

    def dohvatiRedove(self, parsed, use_index):
        conditions, operators = parsed

        if len(conditions) == 0:
            return set()

        first_col, first_val = conditions[0]

        if use_index and first_col in self.indexes:
            result_ids = set(self.indexes[first_col].get_ids(first_val))
        else:
            result_ids = set(
                row["ID"] for row in self.table if row.get(first_col) == first_val
            )

        for i, op in enumerate(operators):
            col, val = conditions[i + 1]

            if use_index and col in self.indexes:
                ids = set(self.indexes[col].get_ids(val))
            else:
                ids = set(row["ID"] for row in self.table if row.get(col) == val)

            if op == "AND":
                result_ids = result_ids & ids
            elif op == "OR":
                result_ids = result_ids | ids

        return result_ids


    def pretraziQuery(self, use_index, agg_str, where_str):
        print(f"[SEARCH] use_index={use_index}, agg={agg_str}, where='{where_str}'")
        func, col = agg_str.split("-")
        parsed = self.parsirajUslov(where_str)
        id_set = self.dohvatiRedove(parsed, use_index)

        print("idset " + str(id_set))

        filtered_rows = [self.row_map[id_] for id_ in id_set if id_ in self.row_map] #mapa da bi o(1) mogli da pristupamo redovima table cije smo id dobili

        print("Broj redova: " + str(len(filtered_rows)))

        if agg_str == "":
            return filtered_rows

        values = [row[col] for row in filtered_rows if col in row]

        if func == "COUNT":
            return len(values)
        elif func == "SUM":
            return sum(values)
        elif func == "AVG":
            return sum(values) / len(values) if values else 0
        elif func == "MIN":
            return min(values) if values else None
        elif func == "MAX":
            return max(values) if values else None


    def obrisiQuery(self, where_str):
        print(f"[DELETE] where='{where_str}'")

        parsed = self.parsirajUslov(where_str)
        id_set = self.dohvatiRedove(parsed, use_index=True)

        for id_ in id_set:
            self.obrisi(id_)

        print(f"Obirsano {len(id_set)} redova  : {where_str}")

    def dodajQuery(self, row_str):
        print(f"[INSERT] row='{row_str}'")
        row_dict = {}
        for pair in row_str.split(','):
            if ':' not in pair:
                continue
            col, val = pair.split(':', 1)
            col = col.strip()
            val = val.strip()
            if col in self.col_types:
                if self.col_types[col] == 'int':
                    val = int(val) if val != '' else 0
                elif self.col_types[col] == 'float':
                    val = float(val) if val != '' else 0.0
            row_dict[col] = val

        row_dict['ID'] = self.next_id
        self.table.append(row_dict)
        self.row_map[self.next_id] = row_dict

        for col in self.indexed_cols:
            value = row_dict.get(col)
            if value is not None:
                self.indexes[col].add(value, self.next_id)

        self.next_id += 1
        print(f"Ubacen novi red ID {row_dict['ID']}")

#imeKolone-tip(str,int,float)-index(ako zelimo index nad tom kolonom)
schema_str = "D1-int,D2-str-index,Fact1-float,Fact2-int"
data_file = "test_data.csv"

system = Main(schema_str)
system.ucitajFajl(data_file)

while True:
    cmd = input("\nUnesi komandu (INSERT / DELETE / SEARCH / EXIT): ").strip().upper()

    if cmd == "EXIT":
        break

    elif cmd == "INSERT":
        row_str = input("Unesi podatke (format kolona:vrijednost, ...): ")
        system.dodajQuery(row_str)

    elif cmd == "DELETE":
        where_str = input("Unesi uslov (npr. D1==5 AND D2=='X'): ")
        system.obrisiQuery(where_str)

    elif cmd == "SEARCH":
        use_index_str = input("Koristi index? (DA/NE): ").strip().lower()
        use_index = use_index_str == "DA"

        agg_str = input("Unesi agregacionu fju (npr. COUNT-D1 ili AVG-Fact1 ... ): ").strip()
        where_str = input("Unesi uslov (npr. D2=='Kategorija-33'): ")

        rez = system.pretraziQuery(use_index, agg_str, where_str)
        print("Rezultat:", rez)
    else:
        print("Nepoznata komanda!")
