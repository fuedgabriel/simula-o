import yfinance as yf
import pandas as pd
import os
import time

ativos = [
"PETR4.SA",
"VALE3.SA",
"ITUB4.SA",
"BBAS3.SA",
"BBDC3.SA",
"WEGE3.SA",
"BPAC11.SA",
"B3SA3.SA",
"BTC-USD",
"ETH-USD",
"GC=F"
]

output_folder = "data_csv"
os.makedirs(output_folder, exist_ok=True)

for ativo in ativos:

    print(f"\nBaixando {ativo}")

    try:

        df = yf.download(
            ativo,
            period="5y",
            interval="1d",
            progress=False
        )

        if df.empty:
            print(f"⚠️ Nenhum dado retornado para {ativo}")
            continue

        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.droplevel(1)

        df = df.reset_index()

        df = df[[
            "Date",
            "Open",
            "High",
            "Low",
            "Close",
            "Volume"
        ]]

        df = df.dropna()

        nome = ativo.replace(".SA","").replace("-","")

        path = f"{output_folder}/{nome}.csv"

        df.to_csv(path,index=False)

        print(f"✅ salvo em {path}")

        time.sleep(1)

    except Exception as e:

        print(f"❌ erro ao baixar {ativo}: {e}")

print("\nDownload finalizado.")