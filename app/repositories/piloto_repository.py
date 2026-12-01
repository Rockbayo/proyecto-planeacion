"""
Repositorio Oficial para Camas Piloto, Cortes Semanales y Causales de Pérdida.
Capa de acceso a datos relacional pura (Clean Architecture - sin streamlit).
"""

from typing import List, Dict, Any, Optional, Tuple
import pandas as pd
from sqlalchemy.orm import Session
from sqlalchemy import text

CAUSALES_OFICIALES = [
    "Torcidos",
    "Tres Puntos",
    "Ramificado",
    "Delgados",
    "D. Mecanico",
    "Vegetativo",
    "Corto",
    "Acaros",
    "Trips",
    "Pseudomonas",
    "Flor Centro Amarillo",
    "Mezcla",
    "Flor Abierta"
]


class PilotoRepository:
    """Acceso y persistencia transaccional ACID para Camas Piloto y Auditoría Agronómica."""

    @staticmethod
    def upsert_ciclo(
        db: Session,
        ciclo_dict: Dict[str, Any],
        cortes_dict: Dict[int, int],
        perdidas_dict: Dict[str, int]
    ) -> int:
        """
        Inserta o actualiza un ciclo piloto y sus cortes y pérdidas en una sola transacción ACID.
        Retorna el ciclo_id.
        """
        upsert_ciclo_sql = text("""
        INSERT INTO ciclos_piloto (
            sede_id, bloque, lado, cama, variedad, fecha_siembra, numero_plantas,
            densidad_siembra, fecha_desbotone, fecha_inicio_produccion,
            dias_a_desbotone, dias_a_inicio_corte, estado, origen_captura
        ) VALUES (
            :sede_id, :bloque, :lado, :cama, :variedad, :fecha_siembra, :numero_plantas,
            :densidad_siembra, :fecha_desbotone, :fecha_inicio_produccion,
            :dias_a_desbotone, :dias_a_inicio_corte, :estado, :origen_captura
        )
        ON CONFLICT(sede_id, bloque, lado, cama, fecha_siembra) DO UPDATE SET
            numero_plantas = excluded.numero_plantas,
            densidad_siembra = excluded.densidad_siembra,
            fecha_desbotone = excluded.fecha_desbotone,
            fecha_inicio_produccion = excluded.fecha_inicio_produccion,
            dias_a_desbotone = excluded.dias_a_desbotone,
            dias_a_inicio_corte = excluded.dias_a_inicio_corte,
            estado = excluded.estado,
            origen_captura = excluded.origen_captura,
            fecha_carga = CURRENT_TIMESTAMP;
        """)

        db.execute(upsert_ciclo_sql, ciclo_dict)

        # Obtener el ciclo_id asignado
        get_id_sql = text("""
        SELECT id FROM ciclos_piloto 
        WHERE sede_id = :sede_id AND bloque = :bloque AND lado = :lado AND cama = :cama AND fecha_siembra = :fecha_siembra;
        """)
        row = db.execute(get_id_sql, {
            "sede_id": ciclo_dict["sede_id"],
            "bloque": ciclo_dict["bloque"],
            "lado": ciclo_dict["lado"],
            "cama": ciclo_dict["cama"],
            "fecha_siembra": ciclo_dict["fecha_siembra"]
        }).fetchone()

        if not row:
            raise RuntimeError("No se pudo obtener el ID del ciclo piloto tras el UPSERT.")

        ciclo_id = int(row[0])

        # UPSERT cortes (1..15)
        upsert_corte_sql = text("""
        INSERT INTO ciclos_piloto_cortes (ciclo_id, numero_corte, tallos_comerciales)
        VALUES (:ciclo_id, :numero_corte, :tallos_comerciales)
        ON CONFLICT(ciclo_id, numero_corte) DO UPDATE SET
            tallos_comerciales = excluded.tallos_comerciales;
        """)
        batch_cortes = [
            {"ciclo_id": ciclo_id, "numero_corte": num_corte, "tallos_comerciales": int(tallos or 0)}
            for num_corte, tallos in cortes_dict.items()
        ]
        if batch_cortes:
            db.execute(upsert_corte_sql, batch_cortes)

        # UPSERT pérdidas (13 causales)
        upsert_perdida_sql = text("""
        INSERT INTO ciclos_piloto_perdidas (ciclo_id, causal, tallos_perdidos)
        VALUES (:ciclo_id, :causal, :tallos_perdidos)
        ON CONFLICT(ciclo_id, causal) DO UPDATE SET
            tallos_perdidos = excluded.tallos_perdidos;
        """)
        batch_perdidas = [
            {"ciclo_id": ciclo_id, "causal": causal, "tallos_perdidos": int(tallos or 0)}
            for causal, tallos in perdidas_dict.items()
        ]
        if batch_perdidas:
            db.execute(upsert_perdida_sql, batch_perdidas)

        return ciclo_id

    @staticmethod
    def contar_ciclos(db: Session, sede_id: str = "CH") -> int:
        sql = text("SELECT COUNT(*) FROM ciclos_piloto WHERE sede_id = :sede;")
        res = db.execute(sql, {"sede": sede_id}).scalar()
        return int(res or 0)

    @staticmethod
    def obtener_resumen_ejecutivo(db: Session, sede_id: str = "CH") -> Dict[str, Any]:
        """Calcula los KPIs consolidados de camas piloto desde SQLite."""
        sql = text("""
        SELECT 
            COUNT(DISTINCT cp.id) as total_camas,
            COUNT(DISTINCT cp.variedad) as total_variedades,
            SUM(cp.numero_plantas) as total_plantas,
            AVG(cp.dias_a_desbotone) as avg_desbotone,
            AVG(cp.dias_a_inicio_corte) as avg_corte,
            COALESCE((SELECT SUM(tallos_comerciales) FROM ciclos_piloto_cortes cpc JOIN ciclos_piloto cp2 ON cpc.ciclo_id = cp2.id WHERE cp2.sede_id = :sede), 0) as total_comerciales,
            COALESCE((SELECT SUM(tallos_perdidos) FROM ciclos_piloto_perdidas cpp JOIN ciclos_piloto cp3 ON cpp.ciclo_id = cp3.id WHERE cp3.sede_id = :sede), 0) as total_perdidos
        FROM ciclos_piloto cp
        WHERE cp.sede_id = :sede;
        """)
        row = db.execute(sql, {"sede": sede_id}).fetchone()

        if not row or row[0] == 0:
            return {
                "tiene_datos": False,
                "total_camas": 0,
                "total_variedades": 0,
                "total_plantas": 0,
                "total_comerciales": 0,
                "total_perdidos": 0,
                "total_brutos": 0,
                "rendimiento_bruto_pct": 0.0,
                "rendimiento_neto_pct": 0.0,
                "merma_campo_pct": 0.0,
                "dias_promedio_desbotone": 0.0,
                "dias_promedio_inicio_corte": 0.0
            }

        tot_camas = int(row[0] or 0)
        tot_vars = int(row[1] or 0)
        tot_plantas = int(row[2] or 0)
        avg_desb = float(row[3] or 0.0)
        avg_corte = float(row[4] or 0.0)
        tot_comerciales = int(row[5] or 0)
        tot_perdidos = int(row[6] or 0)
        tot_brutos = tot_comerciales + tot_perdidos

        rend_bruto_pct = (tot_brutos / max(1, tot_plantas)) * 100.0 if tot_plantas > 0 else 0.0
        rend_neto_pct = (tot_comerciales / max(1, tot_plantas)) * 100.0 if tot_plantas > 0 else 0.0
        merma_pct = (tot_perdidos / max(1, tot_brutos)) * 100.0 if tot_brutos > 0 else 0.0

        return {
            "tiene_datos": True,
            "total_camas": tot_camas,
            "total_variedades": tot_vars,
            "total_plantas": tot_plantas,
            "total_comerciales": tot_comerciales,
            "total_perdidos": tot_perdidos,
            "total_brutos": tot_brutos,
            "rendimiento_bruto_pct": round(rend_bruto_pct, 1),
            "rendimiento_neto_pct": round(rend_neto_pct, 1),
            "merma_campo_pct": round(merma_pct, 1),
            "dias_promedio_desbotone": round(avg_desb, 1),
            "dias_promedio_inicio_corte": round(avg_corte, 1)
        }

    @staticmethod
    def obtener_pareto_causales(
        db: Session,
        sede_id: str = "CH",
        bloque: Optional[str] = None,
        variedad: Optional[str] = None
    ) -> pd.DataFrame:
        """
        Retorna el ranking de las 13 causales con tallos perdidos, porcentaje de descarte,
        porcentaje acumulado y camas afectadas.
        """
        where_clauses = ["cp.sede_id = :sede"]
        params: Dict[str, Any] = {"sede": sede_id}

        if bloque and bloque != "Todos":
            where_clauses.append("cp.bloque = :bloque")
            params["bloque"] = str(bloque)
        if variedad and variedad != "Todas":
            where_clauses.append("LOWER(TRIM(cp.variedad)) = LOWER(TRIM(:var))")
            params["var"] = variedad

        where_str = " AND ".join(where_clauses)

        sql = text(f"""
        SELECT 
            cpp.causal,
            SUM(cpp.tallos_perdidos) as tallos_perdidos,
            COUNT(DISTINCT CASE WHEN cpp.tallos_perdidos > 0 THEN cp.id END) as camas_afectadas
        FROM ciclos_piloto_perdidas cpp
        JOIN ciclos_piloto cp ON cpp.ciclo_id = cp.id
        WHERE {where_str}
        GROUP BY cpp.causal
        ORDER BY tallos_perdidos DESC;
        """)

        df = pd.read_sql(sql, db.bind, params=params)

        if df.empty or df['tallos_perdidos'].sum() == 0:
            # Si no hay registros con filtro, devolver catálogo con ceros
            return pd.DataFrame([
                {
                    "causal": c,
                    "tallos_perdidos": 0,
                    "camas_afectadas": 0,
                    "pct_descarte": 0.0,
                    "pct_acumulado": 0.0
                }
                for c in CAUSALES_OFICIALES
            ])

        total_perdidas = df['tallos_perdidos'].sum()
        df['pct_descarte'] = (df['tallos_perdidos'] / total_perdidas * 100.0).round(2)
        df['pct_acumulado'] = df['pct_descarte'].cumsum().clip(upper=100.0).round(2)
        return df

    @staticmethod
    def obtener_desempeno_por_bloque(db: Session, sede_id: str = "CH") -> pd.DataFrame:
        """Comparativa de rendimiento y merma consolidada por Bloque."""
        sql = text("""
        SELECT 
            cp.bloque,
            COUNT(DISTINCT cp.id) as camas,
            COUNT(DISTINCT cp.variedad) as variedades,
            SUM(cp.numero_plantas) as plantas,
            COALESCE(SUM(cortes.comerciales), 0) as tallos_comerciales,
            COALESCE(SUM(perd.perdidos), 0) as tallos_perdidos,
            COALESCE(SUM(cortes.comerciales), 0) + COALESCE(SUM(perd.perdidos), 0) as tallos_brutos,
            COALESCE(SUM(perd.mezcla), 0) as tallos_mezcla
        FROM ciclos_piloto cp
        LEFT JOIN (
            SELECT ciclo_id, SUM(tallos_comerciales) as comerciales
            FROM ciclos_piloto_cortes
            GROUP BY ciclo_id
        ) cortes ON cp.id = cortes.ciclo_id
        LEFT JOIN (
            SELECT 
                ciclo_id, 
                SUM(tallos_perdidos) as perdidos,
                SUM(CASE WHEN causal = 'Mezcla' THEN tallos_perdidos ELSE 0 END) as mezcla
            FROM ciclos_piloto_perdidas
            GROUP BY ciclo_id
        ) perd ON cp.id = perd.ciclo_id
        WHERE cp.sede_id = :sede
        GROUP BY cp.bloque
        ORDER BY cp.bloque ASC;
        """)

        df = pd.read_sql(sql, db.bind, params={"sede": sede_id})
        if not df.empty:
            plantas_safe = df['plantas'].fillna(1).replace(0, 1)
            brutos_safe = df['tallos_brutos'].fillna(1).replace(0, 1)
            df['rendimiento_neto_pct'] = (df['tallos_comerciales'].fillna(0) / plantas_safe * 100.0).round(1)
            df['rendimiento_bruto_pct'] = (df['tallos_brutos'].fillna(0) / plantas_safe * 100.0).round(1)
            df['merma_campo_pct'] = (df['tallos_perdidos'].fillna(0) / brutos_safe * 100.0).round(1)
            df['alerta_mezcla'] = df['tallos_mezcla'].fillna(0).apply(lambda x: f"Alerta Mezcla ({int(x):,} tll)" if x > 0 else "OK")
        return df

    @staticmethod
    def obtener_desempeno_por_variedad(db: Session, sede_id: str = "CH") -> pd.DataFrame:
        """Desempeño y auditoría de pérdidas por Variedad."""
        sql = text("""
        SELECT 
            cp.variedad,
            COUNT(DISTINCT cp.id) as camas,
            SUM(cp.numero_plantas) as plantas,
            COALESCE(SUM(cortes.comerciales), 0) as tallos_comerciales,
            COALESCE(SUM(perd.perdidos), 0) as tallos_perdidos,
            COALESCE(SUM(cortes.comerciales), 0) + COALESCE(SUM(perd.perdidos), 0) as tallos_brutos,
            COALESCE(SUM(perd.mezcla), 0) as tallos_mezcla,
            COALESCE(SUM(perd.tres_puntos), 0) as tallos_tres_puntos,
            ROUND(AVG(cp.dias_a_desbotone), 1) as avg_dias_desbotone,
            ROUND(AVG(cp.dias_a_inicio_corte), 1) as avg_dias_corte
        FROM ciclos_piloto cp
        LEFT JOIN (
            SELECT ciclo_id, SUM(tallos_comerciales) as comerciales
            FROM ciclos_piloto_cortes
            GROUP BY ciclo_id
        ) cortes ON cp.id = cortes.ciclo_id
        LEFT JOIN (
            SELECT 
                ciclo_id, 
                SUM(tallos_perdidos) as perdidos,
                SUM(CASE WHEN causal = 'Mezcla' THEN tallos_perdidos ELSE 0 END) as mezcla,
                SUM(CASE WHEN causal = 'Tres Puntos' THEN tallos_perdidos ELSE 0 END) as tres_puntos
            FROM ciclos_piloto_perdidas
            GROUP BY ciclo_id
        ) perd ON cp.id = perd.ciclo_id
        WHERE cp.sede_id = :sede
        GROUP BY cp.variedad
        ORDER BY tallos_perdidos DESC;
        """)

        df = pd.read_sql(sql, db.bind, params={"sede": sede_id})
        if not df.empty:
            plantas_safe = df['plantas'].fillna(1).replace(0, 1)
            brutos_safe = df['tallos_brutos'].fillna(1).replace(0, 1)
            df['rendimiento_neto_pct'] = (df['tallos_comerciales'].fillna(0) / plantas_safe * 100.0).round(1)
            df['rendimiento_bruto_pct'] = (df['tallos_brutos'].fillna(0) / plantas_safe * 100.0).round(1)
            df['merma_campo_pct'] = (df['tallos_perdidos'].fillna(0) / brutos_safe * 100.0).round(1)
            df['alerta_mezcla'] = df['tallos_mezcla'].fillna(0).apply(lambda x: f"Riesgo ({int(x):,} tallos)" if x > 0 else "Limpio")
        return df

    @staticmethod
    def obtener_perfil_merma_ml(db: Session, sede_id: str = "CH") -> Dict[str, Dict[str, float]]:
        """
        Retorna la merma histórica por variedad para inyección de features en el motor predictivo ML.
        Formato: { 'variedad_lower': { 'merma_historica_var_pct': float, 'aprov_bruto_var_pct': float } }
        """
        sql = text("""
        SELECT 
            LOWER(TRIM(cp.variedad)) as var_clean,
            SUM(cp.numero_plantas) as plantas,
            COALESCE(SUM(cortes.comerciales), 0) as comerciales,
            COALESCE(SUM(perd.perdidos), 0) as perdidos
        FROM ciclos_piloto cp
        LEFT JOIN (
            SELECT ciclo_id, SUM(tallos_comerciales) as comerciales
            FROM ciclos_piloto_cortes GROUP BY ciclo_id
        ) cortes ON cp.id = cortes.ciclo_id
        LEFT JOIN (
            SELECT ciclo_id, SUM(tallos_perdidos) as perdidos
            FROM ciclos_piloto_perdidas GROUP BY ciclo_id
        ) perd ON cp.id = perd.ciclo_id
        WHERE cp.sede_id = :sede
        GROUP BY LOWER(TRIM(cp.variedad));
        """)

        rows = db.execute(sql, {"sede": sede_id}).fetchall()
        res = {}
        for r in rows:
            v_name = str(r[0])
            plantas = float(r[1] or 0.0)
            comerciales = float(r[2] or 0.0)
            perdidos = float(r[3] or 0.0)
            brutos = comerciales + perdidos

            merma_pct = (perdidos / brutos * 100.0) if brutos > 0 else 0.0
            aprov_bruto = (brutos / plantas * 100.0) if plantas > 0 else 100.0

            res[v_name] = {
                "merma_historica_var_pct": round(merma_pct, 2),
                "aprov_bruto_var_pct": round(aprov_bruto, 2)
            }
        return res
