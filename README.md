# 🧮 LSM-Indexed Mini Database (Python)

This project implements a **lightweight in-memory database** system that supports:
- Insertions, deletions, and queries
- Optional **indexing** using a custom **B+ Tree + LSM (Log-Structured Merge Tree)** hybrid
- Aggregation functions (`COUNT`, `SUM`, `AVG`, `MIN`, `MAX`)
- Simple SQL-like queries (`WHERE`, `AND`, `OR` conditions)
- Data loading from CSV files

It’s a simple educational database engine built completely in Python.

---

## ⚙️ Features

### 🌲 Indexing
- Uses a **3-level LSM-based structure** built from **B+ Trees**.
- Each level has a capacity limit; when exceeded, a **merge** occurs with the next level.
- Each indexed column maintains its own index structure for fast lookups.

### 🗃️ Supported Operations
| Operation | Description | Example |
|------------|--------------|----------|
| **INSERT** | Adds a new record | `INSERT` → `kolona:vrijednost,...` |
| **DELETE** | Deletes rows that match a condition | `DELETE` → `D1==5 AND D2=='X'` |
| **SEARCH** | Retrieves data (with or without index) | `SEARCH` → with aggregation or filtering |
| **EXIT** | Stops the program | `EXIT` |

---

## 🧩 Example Schema Definition

Schema defines the table structure and which columns are indexed:

