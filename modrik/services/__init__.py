"""Service layer: every read and write of application data goes through these functions, which receive the
acting user and enforce the permission matrix (deny by default) and the data scope."""
