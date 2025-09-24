import os, csv
import tkinter as tk
from tkinter import ttk, Menu, messagebox, filedialog
from conexion_fb import conectar_fb
from conn_store import ConnStore
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(BASE_DIR, "icons")

def _load_icon(path):
    try:
        return tk.PhotoImage(file=path)
    except Exception:
        return None

def separatesql(sql: str):
    stmts, buf = [], []
    in_s, in_d = False, False        
    in_lc, in_bc = False, False       
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        nx = sql[i+1] if i+1 < n else ""

        if in_lc:
            if ch == "\n":
                in_lc = False
                buf.append(ch)
            i += 1
            continue

        if in_bc:
            if ch == "*" and nx == "/":
                in_bc = False
                i += 2
            else:
                i += 1
            continue

        if not in_s and not in_d:
            if ch == "-" and nx == "-":
                in_lc = True
                i += 2
                continue
            if ch == "/" and nx == "*":
                in_bc = True
                i += 2
                continue

        if ch == "'" and not in_d:
            in_s = not in_s
            buf.append(ch); i += 1; continue
        if ch == '"' and not in_s:
            in_d = not in_d
            buf.append(ch); i += 1; continue


        if ch == ";" and not in_s and not in_d:
            part = "".join(buf).strip()
            if part:
                stmts.append(part)
            buf = []
            i += 1
            continue

        buf.append(ch)
        i += 1

    last = "".join(buf).strip()
    if last:
        stmts.append(last)
    return stmts

class EditorApp(tk.Frame):
    def __init__(self, master):
        super().__init__(master, bg="#2e2e2e")
        self.master.title("DB Manager – DBeaver Style")
        self.master.geometry("1200x680")
        self.pack(fill=tk.BOTH, expand=True)

        self._icons = {}

        self.connections = []
        self.current_connection = None
        self.store = ConnStore(BASE_DIR)


        self.main_pane = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        self.main_pane.pack(fill=tk.BOTH, expand=True)

        self._build_explorer()
        right = ttk.Panedwindow(self.main_pane, orient=tk.VERTICAL)
        self.main_pane.add(right, weight=4)
        self._build_toolbar_and_editor(right)
        self._build_results(right)


        self._load_connections_from_store()


        self.master.protocol("WM_DELETE_WINDOW", self._on_close)


    def _icon(self, name):
        if name in self._icons:
            return self._icons[name]
        p = os.path.join(ICON_DIR, f"{name}.png")
        img = _load_icon(p) if os.path.exists(p) else None
        self._icons[name] = img
        return img

    def _mark_active_connection(self, cfg_or_none):
        for c in self.connections:
            tid = c.get("tree_id")
            if tid and self.tree.exists(tid):
                self.tree.item(tid, tags=())
        if cfg_or_none:
            tid = cfg_or_none.get("tree_id")
            if tid and self.tree.exists(tid):
                self.tree.item(tid, tags=("active_conn",))

    def _conn_label(self, cfg, active=False):

        base = f"{cfg['host']}:{cfg['path']}"
        return base + ("  [ACTIVE]" if active else "")

    def _refresh_connections_tree(self):
        for c in self.connections:
            tid = c.get("tree_id")
            if not tid or not self.tree.exists(tid):
                continue
            is_active = (self.current_connection is not None and c.get("con") is self.current_connection)
            self.tree.item(tid, text=self._conn_label(c, is_active), tags=("active_conn",) if is_active else ())

    def _build_explorer(self):
        left = tk.Frame(self.main_pane, bg="#353535", width=270)
        self.main_pane.add(left, weight=1)

        style = ttk.Style(self)
        style.theme_use("default")
        style.configure("Explorer.Treeview",
                        background="#353535", fieldbackground="#353535",
                        foreground="white")
        style.map("Explorer.Treeview",
                  background=[("selected", "#4a6984")],
                  foreground=[("selected", "white")])

        self.tree = ttk.Treeview(left, style="Explorer.Treeview")
        self.tree.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        self.tree.tag_configure("active_conn", foreground="#00C853")  # verde

        self.node_conns   = self.tree.insert("", "end", text="Connections", open=True)
        self.node_objects = self.tree.insert("", "end", text="Objects", open=True)

        self.node_tables   = self.tree.insert(self.node_objects, "end", text="Tables", open=True)
        self.node_views    = self.tree.insert(self.node_objects, "end", text="Views", open=False)
        self.node_triggers = self.tree.insert(self.node_objects, "end", text="Triggers", open=False)
        self.node_indexes  = self.tree.insert(self.node_objects, "end", text="Indexes", open=False)
        self.node_seq      = self.tree.insert(self.node_objects, "end", text="Sequences", open=False)
        self.node_procs    = self.tree.insert(self.node_objects, "end", text="Procedures", open=False)
        self.node_funcs    = self.tree.insert(self.node_objects, "end", text="Functions", open=False)
        self.node_packages  = self.tree.insert(self.node_objects, "end", text="Packages", open=True)
        self.node_users     = self.tree.insert(self.node_objects, "end", text="Users", open=True)
        self.node_roles     = self.tree.insert(self.node_objects, "end", text="Roles", open=True)

        self.tree.bind("<<TreeviewSelect>>", self.on_explorer_select)


    def _build_toolbar_and_editor(self, parent):
        top = tk.Frame(parent, bg="#2e2e2e", height=230)
        parent.add(top, weight=1)

        bar = tk.Frame(top, bg="#2e2e2e")
        bar.pack(fill=tk.X, pady=(8, 0))

        def btn(name, text, cmd):
            icon = self._icon(name) if name else None
            b = tk.Button(bar, image=icon, text=(text if icon is None else ""),
                          compound="left",
                          bd=0, relief=tk.FLAT, padx=10, pady=6,
                          fg="black", bg="#2e2e2e", activebackground="#2e2e2e",
                          command=cmd)
            if icon is None:
                b.config(text=text)
            b.pack(side=tk.LEFT, padx=6)
            return b

        btn("new", "New", self.on_new_connection)
        btn("connect", "Connect", self.on_connect)
        btn("reconnect", "Reconnect", self.on_reconnect)
        btn("disconnect", "Disconnect", self.on_disconnect)
        btn("refresh", "Refresh Objects", self.on_refresh_objects)
        btn("ddl", "View DDL", self.on_view_ddl)
        btn("create_table", "Create Table", self.on_create_table)
        btn("diagram", "ER Diagram", self.on_er_diagram)
        btn("pg_migrate", "To Postgres", self.on_migrate_to_postgres)


        self.sql_menu_btn = tk.Menubutton(bar, text="SQL ▼",
                                          bg="#2e2e2e", fg="white",
                                          font=("Arial", 12), bd=0, relief=tk.FLAT)
        sql_menu = Menu(self.sql_menu_btn, tearoff=0, bg="#2e2e2e", fg="white", bd=0)
        sql_menu.add_command(label="Open SQL script", command=self.on_open_script)
        sql_menu.add_command(label="New SQL script",  command=self.on_new_script)
        self.sql_menu_btn.config(menu=sql_menu)
        self.sql_menu_btn.pack(side=tk.LEFT, padx=12)

      
        editor_wrap = tk.Frame(top, bg="#2e2e2e")
        editor_wrap.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.sql_text = tk.Text(editor_wrap, bg="#1e1e1e", fg="white",
                                insertbackground="white", wrap="none",
                                height=8, font=("Courier", 11), bd=0)
        self.sql_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        v_scroll = ttk.Scrollbar(editor_wrap, orient=tk.VERTICAL, command=self.sql_text.yview)
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.sql_text.configure(yscrollcommand=v_scroll.set)

        h_scroll = ttk.Scrollbar(top, orient=tk.HORIZONTAL, command=self.sql_text.xview)
        h_scroll.pack(fill=tk.X, padx=8)
        self.sql_text.configure(xscrollcommand=h_scroll.set)

        bottom_bar = tk.Frame(top, bg="#2e2e2e")
        bottom_bar.pack(fill=tk.X, padx=8, pady=(0, 6))

        tk.Button(bottom_bar, text="▶ Run", bg="orange", fg="black",
                  font=("Arial", 10, "bold"), bd=0, relief=tk.FLAT,
                  command=self.on_run).pack(side=tk.LEFT)

        tk.Button(bottom_bar, text="Export CSV", bg="#2e2e2e", fg="black",
                  bd=0, padx=10, pady=6, command=self.on_export_csv).pack(side=tk.LEFT, padx=12)

    
    def _build_results(self, parent):
        bottom = tk.Frame(parent, bg="#2e2e2e")
        parent.add(bottom, weight=3)

        self.result_tree = ttk.Treeview(bottom, show="headings")
        self.result_tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        vsb = ttk.Scrollbar(bottom, orient="vertical", command=self.result_tree.yview)
        vsb.place(relx=1, rely=0, relheight=1, anchor='ne')
        self.result_tree.configure(yscrollcommand=vsb.set)

    def _load_connections_from_store(self):
        self.connections = self.store.load()
        for cfg in self.connections:
            cfg["con"] = None
            item_id = self.tree.insert(self.node_conns, "end", text=f"{cfg['host']}:{cfg['path']}")
            cfg["tree_id"] = item_id

    def _save_connections(self):
        self.store.save(self.connections)

    def _on_close(self):
        self._save_connections()
        self.master.destroy()
    
    
    def on_er_diagram(self):
        if not self.current_connection:
            from tkinter import messagebox
            return messagebox.showwarning("Sin conexión", "Conéctate primero.")

        import tkinter as tk
        theme = {
            "bg":        "#1e1e1e",
            "panel":     "#2a2a2a",
            "panel_edge":"#404040",
            "title":     "#ffffff",
            "text":      "#d6d6d6",
            "muted":     "#9aa0a6",
            "pk_badge":  "#ffc857",
            "fk_badge":  "#7aa2f7",
            "edge":      "#8ab4f8",
            "edge_lbl":  "#b3e5fc",
        }

        def _round_rect(canvas, x1, y1, x2, y2, r=12, **kw):
            r = max(0, min(r, (x2-x1)//2, (y2-y1)//2))
            return canvas.create_polygon(
                x1+r, y1, x2-r, y1, x2, y1, x2, y1+r,
                x2, y2-r, x2, y2, x2-r, y2, x1+r, y2,
                x1, y2, x1, y2-r, x1, y1+r, x1, y1,
                smooth=True, **kw
            )

        def _badge(canvas, x, y, text, fill, outline="#000000", fg="#000000"):
            r = 16
            _round_rect(canvas, x, y, x+32, y+20, r=10, fill=fill, outline=outline, width=1, tags=("node",))
            canvas.create_text(x+16, y+10, text=text, fill=fg, font=("Arial", 9, "bold"), tags=("node",))

        def _fmt_type(ftype, fsub, flen, fprec, fscale, charlen):
            if ftype == 7:   return "SMALLINT"
            if ftype == 8:   return "INTEGER"
            if ftype == 10:  return "FLOAT"
            if ftype == 27:  return "DOUBLE PRECISION"
            if ftype == 12:  return "DATE"
            if ftype == 13:  return "TIME"
            if ftype == 35:  return "TIMESTAMP"
            if ftype == 14:  return f"CHAR({charlen or flen})"
            if ftype == 37:  return f"VARCHAR({charlen or flen})"
            if ftype == 16:
                if fscale is not None and fscale < 0:
                    p = fprec if fprec and fprec > 0 else 18
                    s = abs(fscale)
                    return (f"NUMERIC({p},{s})" if fsub == 1 else f"DECIMAL({p},{s})")
                return "BIGINT"
            if ftype == 261:
                return "BLOB SUB_TYPE TEXT" if fsub == 1 else f"BLOB SUB_TYPE {0 if fsub is None else fsub}"
            return "BLOB"

        def _fk_child_cardinality(child_table, child_cols):
            c = self.current_connection.cursor()
            c.execute("""
                SELECT TRIM(rf.rdb$field_name), rf.rdb$null_flag
                FROM rdb$relation_fields rf
                WHERE rf.rdb$relation_name = UPPER(?)
            """, (child_table,))
            nn_map = {row[0]: (row[1] == 1) for row in c.fetchall()}
            all_not_null = all(nn_map.get(col.upper(), False) for col in child_cols)

            c.execute("""
                SELECT TRIM(i.rdb$index_name)
                FROM rdb$indices i
                WHERE i.rdb$relation_name = UPPER(?)
                AND i.rdb$unique_flag = 1
            """, (child_table,))
            wanted = [x.upper() for x in child_cols]
            unique_ok = False
            for (idx,) in c.fetchall():
                c.execute("""
                    SELECT TRIM(s.rdb$field_name)
                    FROM rdb$index_segments s
                    WHERE s.rdb$index_name = ?
                    ORDER BY s.rdb$field_position
                """, (idx,))
                segs = [r[0] for r in c.fetchall()]
                if segs == wanted:
                    unique_ok = True
                    break
            return unique_ok, all_not_null

        def _draw_cardinality_marker(canvas, x_edge, y, side, many, optional, color):
            step = -10 if side == "left" else 10

            if optional:
                r = 4
                cx = x_edge + (step * 1)
                canvas.create_oval(cx - r, y - r, cx + r, y + r, outline=color, width=2, tags=("edge",))
  
            if many:
                L = 12 if side == "right" else -12
                base = x_edge + (step * (2 if optional else 1))
                canvas.create_line(base, y, base + L, y - 6, fill=color, width=2, tags=("edge",))
                canvas.create_line(base, y, base + L, y,     fill=color, width=2, tags=("edge",))
                canvas.create_line(base, y, base + L, y + 6, fill=color, width=2, tags=("edge",))
            else:
                L = 8 if side == "right" else -8
                base = x_edge + (step * (2 if optional else 1))
                canvas.create_line(base + L, y - 8, base + L, y + 8, fill=color, width=2, tags=("edge",))

        con = self.current_connection
        cur = con.cursor()

        cur.execute("""
            SELECT TRIM(rdb$relation_name)
            FROM rdb$relations
            WHERE rdb$view_blr IS NULL
            AND (rdb$system_flag IS NULL OR rdb$system_flag = 0)
            ORDER BY 1
        """)
        tables = [r[0] for r in cur.fetchall()]
        if not tables:
            from tkinter import messagebox
            return messagebox.showinfo("ER", "No hay tablas de usuario para diagramar.")

        cols_by_table = {}
        for t in tables:
            cur.execute("""
                SELECT
                TRIM(rf.rdb$field_name),
                f.rdb$field_type, f.rdb$field_sub_type,
                f.rdb$field_length, f.rdb$field_precision,
                f.rdb$field_scale, f.rdb$character_length,
                rf.rdb$null_flag
                FROM rdb$relation_fields rf
                JOIN rdb$fields f ON f.rdb$field_name = rf.rdb$field_source
                WHERE rf.rdb$relation_name = UPPER(?)
                ORDER BY rf.rdb$field_position
            """, (t,))
            cols = []
            for (col, ft, fs, fl, fp, fsc, ch, nn) in cur.fetchall():
                cols.append((col, _fmt_type(ft, fs, fl, fp, fsc, ch), (nn == 1)))
            cols_by_table[t] = cols

        pkcols = {t: [] for t in tables}
        for t in tables:
            cur.execute("""
                SELECT TRIM(s.rdb$field_name)
                FROM rdb$relation_constraints rc
                JOIN rdb$index_segments s ON s.rdb$index_name = rc.rdb$index_name
                WHERE rc.rdb$relation_name = UPPER(?)
                AND rc.rdb$constraint_type = 'PRIMARY KEY'
                ORDER BY s.rdb$field_position
            """, (t,))
            pkcols[t] = [r[0] for r in cur.fetchall()]

        fks = []
        cur.execute("""
            SELECT TRIM(rc.rdb$constraint_name), TRIM(rc.rdb$relation_name), TRIM(rc.rdb$index_name),
                TRIM(ref.rdb$const_name_uq)
            FROM rdb$relation_constraints rc
            JOIN rdb$ref_constraints ref ON ref.rdb$constraint_name = rc.rdb$constraint_name
            WHERE rc.rdb$constraint_type = 'FOREIGN KEY'
            ORDER BY 1
        """)
        for (fkname, child_table, child_index, uq_const) in cur.fetchall():
            cur.execute("""
                SELECT TRIM(rc2.rdb$relation_name), TRIM(rc2.rdb$index_name)
                FROM rdb$relation_constraints rc2
                WHERE rc2.rdb$constraint_name = ?
            """, (uq_const,))
            row = cur.fetchone()
            if not row:
                continue
            parent_table, parent_index = row[0], row[1]

            cur.execute("""
                SELECT TRIM(s.rdb$field_name)
                FROM rdb$index_segments s
                WHERE s.rdb$index_name = ?
                ORDER BY s.rdb$field_position
            """, (child_index,))
            child_cols = [r[0] for r in cur.fetchall()]

            cur.execute("""
                SELECT TRIM(s.rdb$field_name)
                FROM rdb$index_segments s
                WHERE s.rdb$index_name = ?
                ORDER BY s.rdb$field_position
            """, (parent_index,))
            parent_cols = [r[0] for r in cur.fetchall()]

            fks.append({"name": fkname, "child": child_table, "parent": parent_table,
                        "pairs": list(zip(child_cols, parent_cols))})

        win = tk.Toplevel(self)
        win.title("ER Diagram")
        win.configure(bg=theme["bg"])
        win.geometry("1100x640")

        canvas = tk.Canvas(win, bg=theme["bg"], highlightthickness=0)
        hsb = tk.Scrollbar(win, orient="horizontal", command=canvas.xview)
        vsb = tk.Scrollbar(win, orient="vertical",   command=canvas.yview)
        canvas.configure(xscrollcommand=hsb.set, yscrollcommand=vsb.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        win.grid_rowconfigure(0, weight=1)
        win.grid_columnconfigure(0, weight=1)

        referenced = {fk["parent"] for fk in fks}
        order = sorted(tables, key=lambda t: (t not in referenced, t))

        X0, Y0 = 60, 40
        XSTEP = 460
        YSTEP = 230
        COL_H = 22
        BOX_W = 380
        PAD   = 18    

        boxes = {}
        col_anchor = {}

        per_col = max(1, (len(order)+1)//2)
        for idx, t in enumerate(order):
            col = 0 if idx < per_col else 1
            row = idx if idx < per_col else (idx - per_col)
            x1 = X0 + col * XSTEP
            y1 = Y0 + row * YSTEP
            nrows = max(3, len(cols_by_table.get(t, [])))
            x2 = x1 + BOX_W
            y2 = y1 + (60 + nrows * COL_H)

        
            _round_rect(canvas, x1, y1, x2, y2, r=14, fill=theme["panel"], outline=theme["panel_edge"], width=2, tags=("node",))
            canvas.create_rectangle(x1, y1, x2, y1+38, fill=theme["panel"], outline="", tags=("node",))
            canvas.create_text(x1+16, y1+19, anchor="w", text=t, fill=theme["title"], font=("Arial", 16, "bold"), tags=("node",))

         
            y = y1 + 52
            this_pk = set(pkcols.get(t, []))
            child_fk_cols = set()
            for fk in fks:
                if fk["child"] == t:
                    for (cc, _pc) in fk["pairs"]:
                        child_fk_cols.add(cc)

            for (cname, ctype, _nn) in cols_by_table.get(t, []):
                bx = x1 + 12
                if cname in this_pk:
                    _badge(canvas, bx, y-10, "PK", theme["pk_badge"])
                    bx += 36
                if cname in child_fk_cols:
                    _badge(canvas, bx, y-10, "FK", theme["fk_badge"], fg="#0b0b0b")
                    bx += 36

                canvas.create_text(x1+16+(36 if (cname in this_pk or cname in child_fk_cols) else 0),
                                y, anchor="w", text=cname, fill=theme["text"], font=("Menlo", 12, "bold"), tags=("node",))
                canvas.create_text(x2-16, y, anchor="e", text=f":  {ctype}", fill=theme["muted"], font=("Menlo", 12), tags=("node",))

                col_anchor[(t, cname)] = ((x1+x2)//2, y)
                y += COL_H

            boxes[t] = (x1, y1, x2, y2)

        for fk in fks:
            child, parent, pairs = fk["child"], fk["parent"], fk["pairs"]
            if child not in boxes or parent not in boxes or not pairs:
                continue

            (cx1, cy1, cx2, cy2) = boxes[child]
            (px1, py1, px2, py2) = boxes[parent]
            child_col, parent_col = pairs[0][0], pairs[0][1]
            sy = col_anchor.get((child, child_col), (0, (cy1+cy2)//2))[1]
            ey = col_anchor.get((parent, parent_col), (0, (py1+py2)//2))[1]

       
            child_center = (cx1 + cx2) / 2
            parent_center = (px1 + px2) / 2
            if child_center <= parent_center:
           
                sx_edge, side_child = cx2, "right"
                ex_edge, side_parent = px1, "left"
                sx, sy = cx2 + PAD, sy
                ex, ey = px1 - PAD, ey
            else:
               
                sx_edge, side_child = cx1, "left"
                ex_edge, side_parent = px2, "right"
                sx, sy = cx1 - PAD, sy
                ex, ey = px2 + PAD, ey

         
            mx = (sx + ex) // 2
            pts = [sx, sy, mx, sy, mx, ey, ex, ey]
            canvas.create_line(*pts, fill=theme["edge"], width=2, smooth=True, splinesteps=20, tags=("edge",))

            
            child_cols = [cc for (cc, _pc) in pairs]
            unique_ok, all_not_null = _fk_child_cardinality(child, child_cols)
            many = (not unique_ok)
            optional = (not all_not_null)

     
            _draw_cardinality_marker(canvas, ex_edge, ey, side_parent, many=False, optional=False, color=theme["edge"])  # padre = 1
            _draw_cardinality_marker(canvas, sx_edge, sy, side_child, many=many, optional=optional, color=theme["edge"]) # hijo = 1/N u opcional

            mid_label = ("1..1" if unique_ok else "1..N") if all_not_null else ("0..1" if unique_ok else "0..N")
            canvas.create_text(mx, (sy + ey)//2 - 12, text=mid_label, fill=theme["edge_lbl"], font=("Arial", 10, "bold"), tags=("edge",))

        canvas.tag_raise("node")
        canvas.tag_lower("edge")

        
        max_x = max(x2 for (_x1, _y1, x2, _y2) in boxes.values()) + 200
        max_y = max(y2 for (_x1, _y1, _x2, y2) in boxes.values()) + 200
        canvas.config(scrollregion=(0, 0, max_x, max_y))


    def on_new_connection(self):
        dlg = tk.Toplevel(self)
        dlg.title("Nueva conexión Firebird")
        dlg.configure(bg="#2e2e2e")
        dlg.geometry("480x380")
        dlg.grab_set()

        def row(lbl):
            tk.Label(dlg, text=lbl, fg="white", bg="#2e2e2e").pack(anchor="w", padx=12, pady=(10, 0))

        row("Host")
        e_host = tk.Entry(dlg); e_host.insert(0, "127.0.0.1"); e_host.pack(fill=tk.X, padx=12)

        row("Puerto")
        e_port = tk.Entry(dlg); e_port.insert(0, "3050"); e_port.pack(fill=tk.X, padx=12)

        row("Ruta BD dentro del contenedor (ej: /firebird/data/mydb.fdb)")
        path_frame = tk.Frame(dlg, bg="#2e2e2e"); path_frame.pack(fill=tk.X, padx=12)
        e_path = tk.Entry(path_frame); e_path.pack(side=tk.LEFT, fill=tk.X, expand=True)
        def pick():
            p = filedialog.askopenfilename(filetypes=[("Firebird DB","*.fdb"), ("All","*.*")])
            if p:
                e_path.delete(0, tk.END); e_path.insert(0, p)
        tk.Button(path_frame, text="...", command=pick).pack(side=tk.LEFT, padx=5)

        row("Usuario")
        e_user = tk.Entry(dlg); e_user.insert(0, "SYSDBA"); e_user.pack(fill=tk.X, padx=12)

        row("Contraseña")
        e_pwd = tk.Entry(dlg, show="*"); e_pwd.pack(fill=tk.X, padx=12)

        row("Role (opcional)")
        e_role = tk.Entry(dlg); e_role.pack(fill=tk.X, padx=12)

        status_var = tk.StringVar(value="")
        tk.Label(dlg, textvariable=status_var, fg="#c9c9c9", bg="#2e2e2e").pack(anchor="w", padx=12, pady=(6, 0))

        btns = tk.Frame(dlg, bg="#2e2e2e"); btns.pack(fill=tk.X, padx=12, pady=16)

        def read_fields():
            host = e_host.get().strip()
            port = int(e_port.get().strip() or 3050)
            path = e_path.get().strip()
            user = e_user.get().strip()
            pwd  = e_pwd.get().strip()
            role = e_role.get().strip() or None
            return host, port, path, user, pwd, role

        def test_connection():
            host, port, path, user, pwd = read_fields()
            if not (host and port and path and user):
                status_var.set("⚠️ Faltan datos (host/puerto/ruta/usuario).")
                return
            status_var.set("⏳ Probando conexión…")
            dlg.update_idletasks()
            try:
                con = conectar_fb(host, port, path, user, pwd)
                cur = con.cursor(); cur.execute("SELECT 1 FROM RDB$DATABASE"); cur.fetchall()
                con.close()
                status_var.set("✅ Conexión exitosa.")
                messagebox.showinfo("Test Connection", "Conexión exitosa.")
            except Exception as ex:
                status_var.set("❌ Falló la conexión.")
                messagebox.showerror("Test Connection", str(ex))

        def save_and_connect():
            host, port, path, user, pwd, role = read_fields()
            if not (host and port and path and user):
                return messagebox.showwarning("Faltan datos", "Completa host, puerto, ruta, usuario.")
            try:
                con = conectar_fb(host, port, path, user, pwd, role)
            except Exception as ex:
                return messagebox.showerror("No se pudo conectar", str(ex))
            
            label = f"{host}:{path}"
            item_id = self.tree.insert(self.node_conns, "end", text=label)  

            cfg = {
            "host": host, "port": port, "path": path,
            "user": user, "password": pwd, "role": role,
            "con": con, "tree_id": item_id   
            }
            
            self.connections.append(cfg)
            self.current_connection = con
            self._mark_active_connection(cfg)    
            self._refresh_connections_tree()
            self._save_connections()
            messagebox.showinfo("Conectado", f"Conectada la base:\n{host}:{path}")
            self.load_objects()
            dlg.destroy()

        tk.Button(btns, text="Test Connection", command=test_connection,
                  bg="#3b3b3b", fg="white", bd=0, padx=12, pady=6).pack(side=tk.LEFT)
        tk.Button(btns, text="Guardar y conectar", command=save_and_connect,
                  bg="#279969", fg="white", bd=0, padx=12, pady=6).pack(side=tk.LEFT, padx=8)
        tk.Button(btns, text="Cancelar", command=dlg.destroy,
                  bg="#5a5a5a", fg="white", bd=0, padx=12, pady=6).pack(side=tk.RIGHT)

    def on_connect(self):
        sel = self.tree.selection()
        if not sel:
            return messagebox.showwarning("Selecciona", "Elige una conexión en el panel izquierdo.")
        label = self.tree.item(sel[0])["text"]
        for cfg in self.connections:
            if f"{cfg['host']}:{cfg['path']}" == label:
                try:
                    cfg["con"] = conectar_fb(cfg["host"], cfg["port"], cfg["path"], cfg["user"], cfg["password"])
                    self.current_connection = cfg["con"]
                    self._mark_active_connection(cfg)
                    self._refresh_connections_tree()
                    messagebox.showinfo("OK", f"Conectado: {label}")
                    self.load_objects()
                except Exception as ex:
                    messagebox.showerror("Error", str(ex))
                return
        messagebox.showerror("No encontrada", "Esa conexión no está en la lista interna.")

    def on_reconnect(self):
        if not self.current_connection:
            return messagebox.showwarning("Sin conexión", "Crea o selecciona una conexión primero.")
        try:
            self.current_connection.close()
        except Exception:
            pass
        self.on_connect()

    def on_disconnect(self):
        if self.current_connection:
            try:
                self.current_connection.close()
                messagebox.showinfo("Desconectado", "Conexión cerrada.")
            except Exception as ex:
                messagebox.showerror("Error", str(ex))
        self.current_connection = None
        self._mark_active_connection(None)
        self._refresh_connections_tree()


    def on_refresh_objects(self):
        if not self.current_connection:
            return messagebox.showwarning("Sin conexión", "Conéctate primero.")
        self.load_objects()

    def on_view_ddl(self):
        if not self.current_connection:
            return messagebox.showwarning("Sin conexión", "Conéctate primero.")
        sel = self.tree.selection()
        if not sel:
            return messagebox.showwarning("Selecciona", "Elige una tabla en Objects → Tables.")
        node = sel[0]
        parent = self.tree.parent(node)
        text = self.tree.item(node)["text"]
        if parent != self.node_tables:
            return messagebox.showwarning("Solo tablas", "Selecciona una tabla en Objects → Tables.")
        try:
            ddl = self._generate_table_ddl(self.current_connection, text)
        except Exception as ex:
            return messagebox.showerror("DDL error", str(ex))
        self._show_ddl_window(text, ddl)

    def _show_ddl_window(self, title, ddl):
        w = tk.Toplevel(self)
        w.title(f"DDL: {title}")
        w.configure(bg="#2e2e2e")
        w.geometry("800x500")
        txt = tk.Text(w, bg="#1e1e1e", fg="white", insertbackground="white",
                      font=("Courier", 11), wrap="none")
        txt.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        txt.insert("1.0", ddl)
        def copy_all():
            self.clipboard_clear()
            self.clipboard_append(ddl)
            messagebox.showinfo("Copiado", "DDL copiado al portapapeles.")
        tk.Button(w, text="Copiar", command=copy_all, bg="#3b3b3b", fg="white", bd=0, padx=10, pady=6)\
          .pack(anchor="e", padx=8, pady=(0,8))


    def on_create_table(self):
        if not self.current_connection:
            return messagebox.showwarning("Sin conexión", "Conéctate primero.")

        dlg = tk.Toplevel(self)
        dlg.title("Create Table")
        dlg.configure(bg="#2e2e2e")
        dlg.geometry("700x460")
        dlg.grab_set()

        tk.Label(dlg, text="Table name", fg="white", bg="#2e2e2e").pack(anchor="w", padx=12, pady=(10,0))
        e_name = tk.Entry(dlg); e_name.pack(fill=tk.X, padx=12)

        cols_frame = tk.Frame(dlg, bg="#2e2e2e"); cols_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        cols_tree = ttk.Treeview(cols_frame, columns=("name","type","notnull","default","pk"), show="headings")
        for cid, txt, w in (("name","Column",180),("type","Type",180),("notnull","Not Null",80),("default","Default",160),("pk","PK",60)):
            cols_tree.heading(cid, text=txt)
            cols_tree.column(cid, width=w, stretch=True)
        cols_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb = ttk.Scrollbar(cols_frame, orient="vertical", command=cols_tree.yview)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        cols_tree.configure(yscrollcommand=vsb.set)

        TYPES = [
            "INTEGER", "BIGINT", "SMALLINT",
            "VARCHAR(50)", "CHAR(10)",
            "DATE", "TIME", "TIMESTAMP",
            "DOUBLE PRECISION", "FLOAT",
            "DECIMAL(10,2)", "NUMERIC(10,2)",
            "BLOB SUB_TYPE TEXT"
        ]

        def add_column_dialog():
            w = tk.Toplevel(dlg); w.title("Add column"); w.configure(bg="#2e2e2e"); w.geometry("420x280"); w.grab_set()
            def row(lbl):
                tk.Label(w, text=lbl, fg="white", bg="#2e2e2e").pack(anchor="w", padx=12, pady=(10,0))
            row("Name"); e_cname = tk.Entry(w); e_cname.pack(fill=tk.X, padx=12)
            row("Type")
            type_var = tk.StringVar(value=TYPES[0])
            cb = ttk.Combobox(w, values=TYPES, textvariable=type_var, state="readonly")
            cb.pack(fill=tk.X, padx=12)
            nn_var = tk.BooleanVar(value=False)
            pk_var = tk.BooleanVar(value=False)
            row("Constraints")
            tk.Checkbutton(w, text="NOT NULL", variable=nn_var, onvalue=True, offvalue=False,
                           bg="#2e2e2e", fg="white", selectcolor="#2e2e2e").pack(anchor="w", padx=12)
            tk.Checkbutton(w, text="Primary Key", variable=pk_var, onvalue=True, offvalue=False,
                           bg="#2e2e2e", fg="white", selectcolor="#2e2e2e").pack(anchor="w", padx=12)
            row("Default (opcional, ej: 0, 'text', CURRENT_TIMESTAMP)")
            e_def = tk.Entry(w); e_def.pack(fill=tk.X, padx=12)
            def ok():
                cname = e_cname.get().strip()
                ctype = type_var.get().strip()
                cdef  = e_def.get().strip()
                if not cname:
                    return messagebox.showwarning("Falta", "Nombre de columna.")
                cols_tree.insert("", tk.END, values=(cname, ctype, "YES" if nn_var.get() else "", cdef, "YES" if pk_var.get() else ""))
                w.destroy()
            tk.Button(w, text="Agregar", command=ok, bg="#279969", fg="white", bd=0, padx=12, pady=6).pack(pady=12)
            tk.Button(w, text="Cancelar", command=w.destroy, bg="#5a5a5a", fg="white", bd=0, padx=12, pady=6).pack()

        def remove_selected():
            for item in cols_tree.selection():
                cols_tree.delete(item)

        btns = tk.Frame(dlg, bg="#2e2e2e"); btns.pack(fill=tk.X, padx=12, pady=(0,8))
        tk.Button(btns, text="Add column", command=add_column_dialog, bg="#3b3b3b", fg="white", bd=0, padx=10, pady=6).pack(side=tk.LEFT)
        tk.Button(btns, text="Remove", command=remove_selected, bg="#5a5a5a", fg="white", bd=0, padx=10, pady=6).pack(side=tk.LEFT, padx=8)

        def create_table_now():
            tname = e_name.get().strip()
            if not tname:
                return messagebox.showwarning("Falta", "Nombre de tabla.")
            items = cols_tree.get_children()
            if not items:
                return messagebox.showwarning("Falta", "Agrega al menos una columna.")
            cols_def, pk_cols = [], []
            for it in items:
                name, ctype, nn, cdef, pk = cols_tree.item(it)["values"]
                decl = f"{name} {ctype}"
                if cdef:
                    if cdef.upper() not in ("CURRENT_TIMESTAMP","CURRENT_DATE","CURRENT_TIME") and not (cdef.startswith("'") and cdef.endswith("'")) and not cdef.replace(".","",1).isdigit():
                        decl += f" DEFAULT '{cdef}'"
                    else:
                        decl += f" DEFAULT {cdef}"
                if nn == "YES":
                    decl += " NOT NULL"
                cols_def.append(decl)
                if pk == "YES":
                    pk_cols.append(name)
            if pk_cols:
                cols_def.append(f"PRIMARY KEY ({', '.join(pk_cols)})")
            sql = f"CREATE TABLE {tname} (\n  " + ",\n  ".join(cols_def) + "\n);"
            try:
                cur = self.current_connection.cursor()
                cur.execute(sql); self.current_connection.commit()
                messagebox.showinfo("OK", f"Tabla creada:\n{tname}")
                dlg.destroy()
                self.load_objects()
            except Exception as ex:
                messagebox.showerror("Error", str(ex))

        tk.Button(dlg, text="Create", command=create_table_now,
                  bg="#279969", fg="white", bd=0, padx=12, pady=6).pack(pady=(0,10))

 
    def on_explorer_select(self, _evt):
        pass

    def on_run(self):
        if not self.current_connection:
            return messagebox.showwarning("Sin conexión", "Conéctate primero (botón 🔌).")

        try:
            sql = self.sql_text.get("sel.first", "sel.last")
        except tk.TclError:
            sql = self.sql_text.get("1.0", tk.END)
        sql = sql.strip()
        if not sql:
            return messagebox.showwarning("Atención", "Escribe una sentencia SQL.")

        statements = separatesql(sql)
        if not statements:
            return messagebox.showwarning("Atención", "No se encontraron sentencias SQL.")

        cur = self.current_connection.cursor()
        executed = 0
        last_select = None
        did_write = False

        try:
            for stmt in statements:
                low = stmt.strip().lower()

                if low == "commit":
                    self.current_connection.commit()
                    executed += 1
                    continue
                if low == "rollback":
                    self.current_connection.rollback()
                    executed += 1
                    continue

                cur.execute(stmt)
                executed += 1

                if low.startswith("select"):
                    rows = cur.fetchall()
                    cols = [d[0] for d in cur.description]
                    last_select = (cols, rows)
                else:
                    did_write = True

    
            if did_write:
                try:
                    self.current_connection.commit()
                except Exception:
                    pass

            if last_select:
                cols, rows = last_select
                self._load_results(cols, rows)

            messagebox.showinfo("Éxito", f"Se ejecutaron {executed} sentencia(s).")

        except Exception as ex:
            messagebox.showerror("Error SQL", str(ex))

    def on_export_csv(self):
        if not self.result_tree.get_children():
            return messagebox.showwarning("Sin datos", "Ejecuta un SELECT primero.")
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV","*.csv"), ("All","*.*")])
        if not path:
            return
        cols = list(self.result_tree["columns"])
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(cols)
                for iid in self.result_tree.get_children():
                    w.writerow(self.result_tree.item(iid)["values"])
            messagebox.showinfo("Exportado", f"CSV guardado en:\n{path}")
        except Exception as ex:
            messagebox.showerror("Error", str(ex))

    def _load_results(self, cols, rows):
        for r in self.result_tree.get_children():
            self.result_tree.delete(r)
        self.result_tree["columns"] = cols
        for c in cols:
            self.result_tree.heading(c, text=c)
            self.result_tree.column(c, width=150, stretch=True)
        for row in rows:
            self.result_tree.insert("", tk.END, values=row)

    def on_open_script(self):
        path = filedialog.askopenfilename(filetypes=[("SQL","*.sql"), ("All","*.*")])
        if not path: return
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            self.sql_text.delete("1.0", tk.END)
            self.sql_text.insert(tk.END, f.read())

    def on_new_script(self):
        self.sql_text.delete("1.0", tk.END)

   
    def load_objects(self):
        """Rellena las carpetas de Objects leyendo solo system tables."""
        if not self.current_connection:
            return
        c = self.current_connection.cursor()

        def reset_and_fill(node, names):
            
            for i in self.tree.get_children(node):
                self.tree.delete(i)
            for nm in names:
                self.tree.insert(node, "end", text=nm)


        c.execute("""
            SELECT TRIM(rdb$relation_name)
            FROM rdb$relations
            WHERE rdb$view_blr IS NULL
            AND (rdb$system_flag IS NULL OR rdb$system_flag = 0)
            ORDER BY 1
        """)
        reset_and_fill(self.node_tables, [r[0] for r in c.fetchall()])

        
        c.execute("""
            SELECT TRIM(rdb$relation_name)
            FROM rdb$relations
            WHERE rdb$view_blr IS NOT NULL
            AND (rdb$system_flag IS NULL OR rdb$system_flag = 0)
            ORDER BY 1
        """)
        reset_and_fill(self.node_views, [r[0] for r in c.fetchall()])

        
        c.execute("""
            SELECT TRIM(rdb$trigger_name)
            FROM rdb$triggers
            WHERE (rdb$system_flag IS NULL OR rdb$system_flag = 0)
            ORDER BY 1
        """)
        reset_and_fill(self.node_triggers, [r[0] for r in c.fetchall()])

       
        c.execute("""
            SELECT TRIM(rdb$index_name)
            FROM rdb$indices
            WHERE (rdb$system_flag IS NULL OR rdb$system_flag = 0)
            ORDER BY 1
        """)
        reset_and_fill(self.node_indexes, [r[0] for r in c.fetchall()])

        c.execute("""
            SELECT TRIM(rdb$generator_name)
            FROM rdb$generators
            WHERE (rdb$system_flag IS NULL OR rdb$system_flag = 0)
            ORDER BY 1
        """)
        reset_and_fill(self.node_seq, [r[0] for r in c.fetchall()])

        c.execute("""
            SELECT TRIM(rdb$procedure_name)
            FROM rdb$procedures
            WHERE (rdb$system_flag IS NULL OR rdb$system_flag = 0)
            ORDER BY 1
        """)
        reset_and_fill(self.node_procs, [r[0] for r in c.fetchall()])

  
        try:
            c.execute("""
                SELECT TRIM(rdb$function_name)
                FROM rdb$functions
                WHERE (rdb$system_flag IS NULL OR rdb$system_flag = 0)
                ORDER BY 1
            """)
            reset_and_fill(self.node_funcs, [r[0] for r in c.fetchall()])
        except Exception:
            reset_and_fill(self.node_funcs, [])

        try:
            c.execute("""
                SELECT TRIM(rdb$package_name)
                FROM rdb$packages
                WHERE (rdb$system_flag IS NULL OR rdb$system_flag = 0)
                ORDER BY 1
            """)
            reset_and_fill(self.node_packages, [r[0] for r in c.fetchall()])
        except Exception:
     
            reset_and_fill(self.node_packages, [])

        c.execute("""
            SELECT DISTINCT TRIM(rdb$user) AS principal
            FROM rdb$user_privileges
            WHERE rdb$user_type = 8
            ORDER BY 1
        """)
        reset_and_fill(self.node_users, [r[0] for r in c.fetchall()])


        c.execute("""
            SELECT TRIM(rdb$role_name)
            FROM rdb$roles
            ORDER BY 1
        """)
        reset_and_fill(self.node_roles, [r[0] for r in c.fetchall()])

    def _generate_table_ddl(self, con, table_name):
        c = con.cursor()
 
        c.execute("""
            SELECT
            TRIM(rf.rdb$field_name)              AS col_name,
            f.rdb$field_type,
            f.rdb$field_sub_type,
            f.rdb$field_length,
            f.rdb$field_precision,
            f.rdb$field_scale,
            f.rdb$character_length,
            rf.rdb$null_flag,
            COALESCE(rf.rdb$default_source, f.rdb$default_source) AS default_src,
            f.rdb$computed_source                                 AS computed_src
            FROM rdb$relation_fields rf
            JOIN rdb$fields f ON f.rdb$field_name = rf.rdb$field_source
            WHERE rf.rdb$relation_name = UPPER(?)
            ORDER BY rf.rdb$field_position
        """, (table_name,))
        cols = c.fetchall()


        c.execute("""
            SELECT TRIM(s.rdb$field_name)
            FROM rdb$relation_constraints rc
            JOIN rdb$index_segments s ON s.rdb$index_name = rc.rdb$index_name
            WHERE rc.rdb$relation_name = UPPER(?)
            AND rc.rdb$constraint_type = 'PRIMARY KEY'
            ORDER BY s.rdb$field_position
        """, (table_name,))
        pk_cols = [r[0] for r in c.fetchall()]

        col_lines = []
        for (name, ftype, fsub, flen, fprec, fscale, charlen,
            nullflag, defsrc, comp_src) in cols:

         
            if comp_src and comp_src.strip():
                expr = comp_src.strip()
       
                low = expr.lower()
                if "computed" in low:
                    col_lines.append(f"{name} {expr}")
                else:
           
                    col_lines.append(f"{name} COMPUTED BY {expr}")
                continue


            decl = f"{name} " + self._fb_type_decl(ftype, fsub, flen, fprec, fscale, charlen)

        
            if defsrc and defsrc.strip():
                decl += " " + defsrc.strip()

      
            if nullflag == 1:
                decl += " NOT NULL"

            col_lines.append(decl)

        if pk_cols:
            col_lines.append(f"PRIMARY KEY ({', '.join(pk_cols)})")

        return "CREATE TABLE " + table_name + " (\n  " + ",\n  ".join(col_lines) + "\n);"

    def _fb_type_decl(self, ftype, fsub, flen, fprec, fscale, charlen):
        if ftype == 7:   return "SMALLINT"
        if ftype == 8:   return "INTEGER"
        if ftype == 10:  return "FLOAT"
        if ftype == 27:  return "DOUBLE PRECISION"
        if ftype == 12:  return "DATE"
        if ftype == 13:  return "TIME"
        if ftype == 35:  return "TIMESTAMP"
        if ftype == 14:
            n = charlen or flen
            return f"CHAR({n})"
        if ftype == 37:
            n = charlen or flen
            return f"VARCHAR({n})"
        if ftype == 16:
            if fscale is not None and fscale < 0:
                p = fprec if fprec and fprec > 0 else 18
                s = abs(fscale)
                if fsub == 1:
                    return f"NUMERIC({p},{s})"
                else:
                    return f"DECIMAL({p},{s})"
            return "BIGINT"
        if ftype == 261:
            if fsub == 1:
                return "BLOB SUB_TYPE TEXT"
            return f"BLOB SUB_TYPE {0 if fsub is None else fsub}"
        return f"/* TYPE {ftype} SUBTYPE {fsub} LEN {flen} */ BLOB"
 
    def on_migrate_to_postgres(self):
        if not self.current_connection:
            from tkinter import messagebox
            return messagebox.showwarning("Sin conexión", "Conéctate primero a una base Firebird.")
        try:
            import psycopg2
        except Exception:
            return messagebox.showerror("Falta dependencia", "pip install psycopg2-binary")

        dlg = tk.Toplevel(self); dlg.title("Migrar a PostgreSQL")
        dlg.configure(bg="#2e2e2e"); dlg.geometry("420x420"); dlg.grab_set()

        def row(lbl):
            tk.Label(dlg, text=lbl, fg="white", bg="#2e2e2e").pack(anchor="w", padx=12, pady=(10,0))

        row("Host");    e_host = tk.Entry(dlg); e_host.insert(0, "127.0.0.1"); e_host.pack(fill=tk.X, padx=12)
        row("Puerto");  e_port = tk.Entry(dlg); e_port.insert(0, "5432");      e_port.pack(fill=tk.X, padx=12)
        row("Base");    e_db   = tk.Entry(dlg);                                e_db.pack(fill=tk.X, padx=12)
        row("Usuario"); e_user = tk.Entry(dlg);                                 e_user.pack(fill=tk.X, padx=12)
        row("Clave");   e_pwd  = tk.Entry(dlg, show="*");                       e_pwd.pack(fill=tk.X, padx=12)
        row("Schema destino (ej. fb_ventas_2025)"); e_schema = tk.Entry(dlg);  e_schema.pack(fill=tk.X, padx=12)

        clean_var = tk.BooleanVar(value=False)
        tk.Checkbutton(dlg, text="Limpiar schema antes (DROP SCHEMA ... CASCADE)",
                    variable=clean_var, bg="#2e2e2e", fg="white",
                    selectcolor="#2e2e2e").pack(anchor="w", padx=12, pady=(8,0))

        info = tk.StringVar(value="Se migrarán: tablas, PK/FK, índices, secuencias, vistas y datos.\n"
                                "Procedures/functions/triggers/packages/users/roles → export_pg_leftovers.sql")
        tk.Label(dlg, textvariable=info, fg="#c9c9c9", bg="#2e2e2e", justify="left").pack(fill=tk.X, padx=12, pady=8)

        def go():
            host = e_host.get().strip()
            port = int(e_port.get().strip() or 5432)
            db   = e_db.get().strip()
            usr  = e_user.get().strip()
            pwd  = e_pwd.get().strip()
            sch  = (e_schema.get().strip() or "").strip()
            if not (host and port and db and usr and sch):
                return messagebox.showwarning("Datos incompletos", "Completa host, puerto, base, usuario y schema.")
            dlg.destroy()
            self._migrate_fb_to_pg(host, port, db, usr, pwd, schema=sch, clean_schema=clean_var.get())

        tk.Button(dlg, text="Migrar", command=go, bg="#279969", fg="white", bd=0, padx=12, pady=6).pack(pady=12)
        tk.Button(dlg, text="Cancelar", command=dlg.destroy, bg="#5a5a5a", fg="white", bd=0, padx=12, pady=6).pack()

    def _fb_to_pg_type(self, ftype, fsub, flen, fprec, fscale, charlen):
        """Mapa Firebird -> PostgreSQL (aproximado)."""
   
        if ftype == 7:   return "SMALLINT"
        if ftype == 8:   return "INTEGER"
        if ftype == 16:
            if fscale is not None and fscale < 0:
                p = fprec if fprec and fprec > 0 else 18
                s = abs(fscale)
                return f"NUMERIC({p},{s})"
            return "BIGINT"
        if ftype == 10:  return "REAL"
        if ftype == 27:  return "DOUBLE PRECISION"
        if ftype == 12:  return "DATE"
        if ftype == 13:  return "TIME"
        if ftype == 35:  return "TIMESTAMP"
        if ftype == 14:  return f"CHAR({charlen or flen})"
        if ftype == 37:  return f"VARCHAR({charlen or flen})"
        if ftype == 261:
            return "TEXT" if fsub == 1 else "BYTEA"
        return "TEXT"

    def _migrate_fb_to_pg(self, host, port, db, user, password, schema="public", clean_schema=False):
        import psycopg2
        from tkinter import messagebox

        def norm(x: str) -> str:
            return (x or "").strip().lower()

        con_fb = self.current_connection
        if not con_fb:
            return messagebox.showwarning("Sin conexión", "Conéctate primero a Firebird.")
        cur_fb = con_fb.cursor()

        try:
            con_pg = psycopg2.connect(host=host, port=port, dbname=db, user=user, password=password)
            con_pg.autocommit = False
        except Exception as ex:
            return messagebox.showerror("PG error", f"No pude conectar a PostgreSQL:\n{ex}")
        cur_pg = con_pg.cursor()

        schema = norm(schema or "public")

        leftovers_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "export_pg_leftovers.sql")
        leftovers = []

        try:
            if clean_schema:
                cur_pg.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE;")
            cur_pg.execute(f"CREATE SCHEMA IF NOT EXISTS {schema};")
            cur_pg.execute(f"SET search_path TO {schema};")

            cur_fb.execute("""
                SELECT TRIM(rdb$relation_name)
                FROM rdb$relations
                WHERE rdb$view_blr IS NULL
                AND (rdb$system_flag IS NULL OR rdb$system_flag = 0)
                ORDER BY 1
            """)
            tables_raw = [r[0] for r in cur_fb.fetchall()]
            tables = [norm(t) for t in tables_raw]

       
            cols_map = {}
            for t_raw, t in zip(tables_raw, tables):
                cur_fb.execute("""
                    SELECT
                    TRIM(rf.rdb$field_name),
                    f.rdb$field_type, f.rdb$field_sub_type,
                    f.rdb$field_length, f.rdb$field_precision,
                    f.rdb$field_scale, f.rdb$character_length,
                    rf.rdb$null_flag,
                    COALESCE(rf.rdb$default_source, f.rdb$default_source)
                    FROM rdb$relation_fields rf
                    JOIN rdb$fields f ON f.rdb$field_name = rf.rdb$field_source
                    WHERE rf.rdb$relation_name = UPPER(?)
                    ORDER BY rf.rdb$field_position
                """, (t_raw,))
                cols_map[t] = cur_fb.fetchall()

            pk_map = {}
            for t_raw, t in zip(tables_raw, tables):
                cur_fb.execute("""
                    SELECT TRIM(s.rdb$field_name)
                    FROM rdb$relation_constraints rc
                    JOIN rdb$index_segments s ON s.rdb$index_name = rc.rdb$index_name
                    WHERE rc.rdb$relation_name = UPPER(?) AND rc.rdb$constraint_type = 'PRIMARY KEY'
                    ORDER BY s.rdb$field_position
                """, (t_raw,))
                pk_map[t] = [norm(r[0]) for r in cur_fb.fetchall()]

            fk_list = []
            cur_fb.execute("""
                SELECT TRIM(rc.rdb$constraint_name), TRIM(rc.rdb$relation_name), TRIM(rc.rdb$index_name),
                    TRIM(ref.rdb$const_name_uq)
                FROM rdb$relation_constraints rc
                JOIN rdb$ref_constraints ref ON ref.rdb$constraint_name = rc.rdb$constraint_name
                WHERE rc.rdb$constraint_type = 'FOREIGN KEY'
            """)
            for (fkname_raw, child_tab_raw, child_idx, uq_const) in cur_fb.fetchall():
                cur_fb.execute("""
                    SELECT TRIM(rc2.rdb$relation_name), TRIM(rc2.rdb$index_name)
                    FROM rdb$relation_constraints rc2
                    WHERE rc2.rdb$constraint_name = ?
                """, (uq_const,))
                row = cur_fb.fetchone()
                if not row:
                    continue
                parent_tab_raw, parent_idx = row[0], row[1]

                cur_fb.execute("""
                    SELECT TRIM(s.rdb$field_name)
                    FROM rdb$index_segments s
                    WHERE s.rdb$index_name = ?
                    ORDER BY s.rdb$field_position
                """, (child_idx,))
                child_cols = [norm(r[0]) for r in cur_fb.fetchall()]

                cur_fb.execute("""
                    SELECT TRIM(s.rdb$field_name)
                    FROM rdb$index_segments s
                    WHERE s.rdb$index_name = ?
                    ORDER BY s.rdb$field_position
                """, (parent_idx,))
                parent_cols = [norm(r[0]) for r in cur_fb.fetchall()]

                fk_list.append((norm(fkname_raw), norm(child_tab_raw), child_cols, norm(parent_tab_raw), parent_cols))

            idx_map = []
            cur_fb.execute("""
                SELECT TRIM(i.rdb$relation_name), TRIM(i.rdb$index_name), COALESCE(i.rdb$unique_flag,0)
                FROM rdb$indices i
                WHERE (i.rdb$system_flag IS NULL OR i.rdb$system_flag=0)
            """)
            for (rel_raw, idx_raw, uniq) in cur_fb.fetchall():
                rel = norm(rel_raw)
                idx = norm(idx_raw)
                cur_fb.execute("""
                    SELECT TRIM(s.rdb$field_name)
                    FROM rdb$index_segments s
                    WHERE s.rdb$index_name = ?
                    ORDER BY s.rdb$field_position
                """, (idx_raw,))
                segs = [norm(r[0]) for r in cur_fb.fetchall()]
                if segs == pk_map.get(rel, []):
                    continue
                idx_map.append((rel, idx, bool(uniq), segs))

            cur_fb.execute("""
                SELECT TRIM(rdb$generator_name)
                FROM rdb$generators
                WHERE rdb$system_flag IS NULL OR rdb$system_flag = 0
            """)
            generators = [norm(r[0]) for r in cur_fb.fetchall()]

            cur_fb.execute("""
                SELECT TRIM(rdb$relation_name), rdb$view_source
                FROM rdb$relations
                WHERE rdb$view_blr IS NOT NULL
                AND (rdb$system_flag IS NULL OR rdb$system_flag = 0)
            """)
            views = [(norm(r[0]), (r[1] or "").strip()) for r in cur_fb.fetchall()]

            cur_fb.execute("SELECT TRIM(rdb$procedure_name), rdb$procedure_source FROM rdb$procedures")
            for (n, s) in cur_fb.fetchall():
                leftovers.append(f"-- PROCEDURE {n}\n{(s or '').strip()}\n")
            try:
                cur_fb.execute("SELECT TRIM(rdb$function_name), rdb$function_source FROM rdb$functions")
                for (n, s) in cur_fb.fetchall():
                    leftovers.append(f"-- FUNCTION {n}\n{(s or '').strip()}\n")
            except Exception:
                pass
            cur_fb.execute("SELECT TRIM(rdb$trigger_name), rdb$trigger_source FROM rdb$triggers")
            for (n, s) in cur_fb.fetchall():
                leftovers.append(f"-- TRIGGER {n}\n{(s or '').strip()}\n")
            try:
                cur_fb.execute("SELECT TRIM(rdb$package_name), rdb$package_header_source, rdb$package_body_source FROM rdb$packages")
                for (n, h, b) in cur_fb.fetchall():
                    leftovers.append(f"-- PACKAGE {n} HEADER\n{(h or '').strip()}\n-- PACKAGE {n} BODY\n{(b or '').strip()}\n")
            except Exception:
                pass
            cur_fb.execute("SELECT TRIM(rdb$role_name) FROM rdb$roles")
            for (rn,) in cur_fb.fetchall():
                leftovers.append(f"-- ROLE {rn} (crear como rol en PG si aplica)\nCREATE ROLE {norm(rn)};\n")
            cur_fb.execute("""
                SELECT DISTINCT TRIM(rdb$user)
                FROM rdb$user_privileges
                WHERE rdb$user_type = 8
            """)
            for (u,) in cur_fb.fetchall():
                leftovers.append(f"-- USER {u} (crear en PG con contraseña y privilegios equivalentes)\n")

            for t in tables:
                col_defs = []
                for (cname_raw, ft, fs, fl, fp, fsc, ch, nn, default_src) in cols_map[t]:
                    cname = norm(cname_raw)
                    pgtype = self._fb_to_pg_type(ft, fs, fl, fp, fsc, ch)
                    line = f"{cname} {pgtype}"
                    if default_src:
                        ds = default_src.strip()
                        if ds.upper().startswith("DEFAULT "):
                            ds = ds[8:].strip()
                        line += f" DEFAULT {ds}"
                    if nn == 1:
                        line += " NOT NULL"
                    col_defs.append(line)

                ddl = f"CREATE TABLE {schema}.{t} (\n  " + ",\n  ".join(col_defs)
                if pk_map.get(t):
                    pkcols = ", ".join(pk_map[t])
                    ddl += f",\n  PRIMARY KEY ({pkcols})"
                ddl += "\n);"
                cur_pg.execute(ddl)

            for t_raw, t in zip(tables_raw, tables):
                cur_fb.execute(f"SELECT * FROM {t_raw}")
                rows = cur_fb.fetchall()
                if not rows:
                    continue
                col_names = [norm(desc[0]) for desc in cur_fb.description]
                cols_pg   = ", ".join(col_names)
                placeholders = ", ".join(["%s"] * len(col_names))
                ins = f"INSERT INTO {schema}.{t} ({cols_pg}) VALUES ({placeholders})"
                for i in range(0, len(rows), 1000):
                    batch = rows[i:i+1000]
                    cur_pg.executemany(ins, batch)

            for (rel, idx, uniq, segs) in idx_map:
                cols = ", ".join(segs)
                if uniq:
                    cur_pg.execute(f"CREATE UNIQUE INDEX {idx} ON {schema}.{rel} ({cols});")
                else:
                    cur_pg.execute(f"CREATE INDEX {idx} ON {schema}.{rel} ({cols});")

            for g in generators:
                cur_pg.execute(
                    "DO $$ BEGIN "
                    "IF NOT EXISTS (SELECT 1 FROM pg_class c "
                    "  JOIN pg_namespace n ON n.oid=c.relnamespace "
                    f"  WHERE c.relkind='S' AND c.relname='{g}' AND n.nspname='{schema}') THEN "
                    f"  EXECUTE 'CREATE SEQUENCE {schema}.{g}'; "
                    "END IF; END $$;"
                )

            for (vname, vsource) in views:
                if not vsource:
                    continue
                sql = vsource.strip().rstrip(";")
                cur_pg.execute(f"DROP VIEW IF EXISTS {schema}.{vname} CASCADE;")
                try:
                    cur_pg.execute(f"CREATE VIEW {schema}.{vname} AS {sql};")
                except Exception as _exv:
                    leftovers.append(f"-- VIEW {vname} (no se pudo crear automáticamente)\n{sql}\n/* {_exv} */\n")

   
            for (fkname, child_tab, child_cols, parent_tab, parent_cols) in fk_list:
                child = ", ".join(child_cols)
                parent = ", ".join(parent_cols)
                cur_pg.execute(
                    f"ALTER TABLE {schema}.{child_tab} "
                    f"ADD CONSTRAINT {fkname} FOREIGN KEY ({child}) "
                    f"REFERENCES {schema}.{parent_tab} ({parent});"
                )

            con_pg.commit()

    
            if leftovers:
                with open(leftovers_path, "w", encoding="utf-8") as f:
                    f.write("-- Elementos no migrados automáticamente a PostgreSQL\n")
                    f.write("\n\n".join(leftovers))

            messagebox.showinfo(
                "Migración completa",
                "Migración a PostgreSQL finalizada.\n"
            )

        except Exception as ex:
            try: con_pg.rollback()
            except Exception: pass
            messagebox.showerror("Error de migración", str(ex))
        finally:
            try: cur_pg.close()
            except Exception: pass
            try: con_pg.close()
            except Exception: pass


def abrir_editor(parent=None):
    if parent is None:
        root = tk.Tk()
    else:
        root = tk.Toplevel(parent)
    EditorApp(root)
    root.mainloop()

if __name__ == "__main__":
    abrir_editor()
