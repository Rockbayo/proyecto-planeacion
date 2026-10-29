import pandas as pd

df = pd.read_excel("Siembra Actual (16).xlsx")
print("Columns:", df.columns.tolist())
print(df[['Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Área (m2)', 'Total plantas']].head(20))
print("\nStats on Total plantas:")
print(df['Total plantas'].describe())

# Look at distribution of Total plantas
print("\nQuantiles of Total plantas:")
print(df['Total plantas'].quantile([0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]))

