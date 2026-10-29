import pandas as pd

df = pd.read_excel("Siembra Actual (16).xlsx")

# Buscar Bloque 03
b03 = df[df['Bloque'].astype(str).str.contains('3', na=False)]
print("Camas en Siembra Actual Bloque 03:")
print(b03[['Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Área (m2)', 'Total plantas']].head(25))
print("\nStats Bloque 03 Total plantas:")
print(b03['Total plantas'].describe())

# Buscar Skylie o Cushion en toda la finca
cush = df[df['Flor'].astype(str).str.lower() == 'cushion']
print("\nStats Cushion Total plantas en finca:")
print(cush['Total plantas'].describe())

# Buscar si existe Skylie
skylie = df[df['Variedad'].astype(str).str.lower().str.contains('skylie')]
print("\nSkylie en Siembra Actual:")
print(skylie[['Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Total plantas']])

