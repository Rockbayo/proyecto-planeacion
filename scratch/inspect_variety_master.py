import pandas as pd

try:
    df_var = pd.read_excel("ListaDeVariedad_master.xlsx")
    print("Columns in ListaDeVariedad_master:", df_var.columns.tolist())
    sk = df_var[df_var['Variedad'].astype(str).str.lower().str.contains('skylie')]
    print("Skylie in ListaDeVariedad_master:")
    print(sk)
except Exception as e:
    print("Error:", e)

try:
    df_est = pd.read_excel("data/Estructura.xlsx")
    print("\nColumns in Estructura.xlsx:", df_est.columns.tolist())
    print(df_est.head(10))
except Exception as e:
    print("Error:", e)

