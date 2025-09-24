import firebirdsql as fb

def conectar_fb(host, port, database, user, password):

    try:
        return fb.connect(
            host=host, port=int(port), database=database,
            user=user, password=password, charset="UTF8",
            wire_crypt=False
        )
    except Exception:
        return fb.connect(
            host=host, port=int(port), database=database,
            user=user, password=password, charset="UTF8", wire_crypt=False
        )
