import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

class OtimizadorEstrategias:
    def __init__(self, ativos, capital_inicial=1000.0, aporte_por_operacao=100.0):
        self.ativos = ativos
        self.capital_inicial = capital_inicial
        self.aporte = aporte_por_operacao
        
        self.dados = {}
        self.resultados = []
        self.janelas = [63, 90]

        entradas_permitidas = ['Media_Minima', 'Down_Volatility']
        saidas_permitidas = [
            'Media_Minima', 
            'Media_Valor', 
            'Media_Maxima', 
            'Down_Volatility', 
            'Upper_Volatility'
        ]
        stop_losses = ['ATR', '3SD']
        
        self.combinacoes = []
        for entrada in entradas_permitidas:
            for saida in saidas_permitidas:
                if entrada != saida:
                    for sl in stop_losses:
                        self.combinacoes.append((entrada, saida, sl))

    def preparar_dados(self):
        dias_historico = (5 * 365) + 130 
        print(f"Baixando dados para {len(self.ativos)} ativos (Últimos 5 ANOS)...")
        hoje = datetime.today()
        inicio = hoje - timedelta(days=dias_historico)
        
        for ativo in self.ativos:
            try:
                df_raw = yf.download(ativo, start=inicio, end=hoje, progress=False)
                if isinstance(df_raw.columns, pd.MultiIndex):
                    df_raw.columns = df_raw.columns.droplevel(1)
                
                if df_raw.empty:
                    continue

                self.dados[ativo] = {}
                
                for janela in self.janelas:
                    df = df_raw.copy()
                    
                    df['Media_Minima'] = df['Low'].rolling(janela).mean()
                    df['Media_Maxima'] = df['High'].rolling(janela).mean()
                    df['Media_Valor'] = df['Close'].rolling(janela).mean()
                    
                    retornos = df['Close'].pct_change(fill_method=None)
                    df['Kairi_Index'] = (retornos.rolling(janela).std() * np.sqrt(252)) / 2
                    
                    df['Upper_Volatility'] = df['Media_Valor'] * (1 + df['Kairi_Index'])
                    df['Down_Volatility'] = df['Media_Valor'] * (1 - df['Kairi_Index'])
                    
                    tr = pd.concat([df['High']-df['Low'], np.abs(df['High']-df['Close'].shift()), np.abs(df['Low']-df['Close'].shift())], axis=1).max(axis=1)
                    df['ATR'] = tr.rolling(janela).mean()
                    df['Std_Dev'] = df['Close'].rolling(janela).std()
                    
                    self.dados[ativo][janela] = df.dropna()
                    
            except Exception as e:
                print(f"Erro ao baixar {ativo}: {e}")

    def testar_estrategia(self, ativo, janela, entrada, saida, tipo_stop):
        df = self.dados[ativo][janela]
        capital_disponivel = self.capital_inicial
        trades_abertos = []
        historico_retornos_abs = []
        
        equity_curve = []
        
        for data, row in df.iterrows():
            preco_atual = row['Close']
            
            # Saídas
            trades_restantes = []
            for trade in trades_abertos:
                saiu = False
                
                if preco_atual <= trade['stop_loss']: 
                    retorno_abs = ((preco_atual - trade['preco']) / trade['preco']) * self.aporte
                    capital_disponivel += (self.aporte + retorno_abs)
                    historico_retornos_abs.append(retorno_abs)
                    saiu = True
                
                elif preco_atual >= row[saida]: 
                    retorno_abs = ((preco_atual - trade['preco']) / trade['preco']) * self.aporte
                    capital_disponivel += (self.aporte + retorno_abs)
                    historico_retornos_abs.append(retorno_abs)
                    saiu = True
                    
                if not saiu:
                    trades_restantes.append(trade)
                    
            trades_abertos = trades_restantes
            
            # Entradas
            if preco_atual < row[entrada]:
                if capital_disponivel >= self.aporte:
                    sl = preco_atual - (row['ATR'] * 2) if tipo_stop == 'ATR' else preco_atual - (row['Std_Dev'] * 3)
                    trades_abertos.append({'preco': preco_atual, 'stop_loss': sl})
                    capital_disponivel -= self.aporte

            # MTM Diário
            mtm = capital_disponivel + sum(((preco_atual / t['preco']) * self.aporte) for t in trades_abertos)
            equity_curve.append(mtm)

        if trades_abertos:
            preco_final = df.iloc[-1]['Close']
            for trade in trades_abertos:
                ret_abs = ((preco_final - trade['preco']) / trade['preco']) * self.aporte
                historico_retornos_abs.append(ret_abs)

        # Retornos baseados no ANO CALENDÁRIO (ex: 2022, 2023...)
        equity_series = pd.Series(equity_curve, index=df.index)
        anos_presentes = sorted(list(set(equity_series.index.year)))
        
        ultimos_5_anos = anos_presentes[-5:]
        # Preenchimento de segurança caso tenha menos de 5 anos de dados na API
        while len(ultimos_5_anos) < 5:
            ultimos_5_anos.insert(0, ultimos_5_anos[0] - 1)
            
        retornos_anuais = {}
        for ano in ultimos_5_anos:
            serie_ano = equity_series[equity_series.index.year == ano]
            if not serie_ano.empty:
                cap_final_ano = serie_ano.iloc[-1]
                idx_anterior = equity_series.index.year < ano
                if idx_anterior.any():
                    cap_inicio_ano = equity_series[idx_anterior].iloc[-1]
                else:
                    cap_inicio_ano = self.capital_inicial
                
                ret_ano = ((cap_final_ano - cap_inicio_ano) / cap_inicio_ano) * 100
                retornos_anuais[ano] = ret_ano
            else:
                retornos_anuais[ano] = 0.0

        # Métricas Globais
        lucro_total = equity_curve[-1] - self.capital_inicial
        rentabilidade_pct_total = (lucro_total / self.capital_inicial) * 100
        
        # Só calcula CAGR se o saldo não foi zerado (evita erro de raiz negativa)
        if (self.capital_inicial + lucro_total) > 0:
            cagr_pct = (((self.capital_inicial + lucro_total) / self.capital_inicial) ** (1/5) - 1) * 100
        else:
            cagr_pct = -100.0

        total_trades = len(historico_retornos_abs)
        ganhos = [r for r in historico_retornos_abs if r > 0]
        win_rate = (len(ganhos) / total_trades * 100) if total_trades > 0 else 0

        return rentabilidade_pct_total, cagr_pct, retornos_anuais, ultimos_5_anos, win_rate, total_trades

    def executar_otimizacao(self):
        print(f"\nTestando estratégias nos últimos 5 ANOS e separando por Ano Calendário...")
        for ativo in self.dados.keys():
            for janela in self.janelas:
                for entrada, saida, sl in self.combinacoes:
                    rentab, cagr, ret_anuais, anos_labels, win_rate, total_trades = self.testar_estrategia(ativo, janela, entrada, saida, sl)
                    
                    if total_trades > 0:
                        self.resultados.append({
                            'Ativo': ativo,
                            'Estrategia_Config': f"{entrada} -> {saida} | Stop: {sl}",
                            'Entrada': entrada,
                            'Saida': saida,
                            'Stop_Loss': sl,
                            'Janela': janela,
                            'Rentab_5A_%': round(rentab, 2),
                            'CAGR_%': round(cagr, 2),
                            'Ano1_Lbl': anos_labels[0], 'Ano1_%': round(ret_anuais[anos_labels[0]], 2),
                            'Ano2_Lbl': anos_labels[1], 'Ano2_%': round(ret_anuais[anos_labels[1]], 2),
                            'Ano3_Lbl': anos_labels[2], 'Ano3_%': round(ret_anuais[anos_labels[2]], 2),
                            'Ano4_Lbl': anos_labels[3], 'Ano4_%': round(ret_anuais[anos_labels[3]], 2),
                            'Ano5_Lbl': anos_labels[4], 'Ano5_%': round(ret_anuais[anos_labels[4]], 2),
                            'Win_Rate_%': round(win_rate, 2),
                            'Qtd_Aportes': total_trades
                        })

    def exibir_relatorios_organizados(self):
        if not self.resultados:
            print("Nenhuma operação foi realizada.")
            return

        df_res = pd.DataFrame(self.resultados)
        df_res.sort_values(by=['Ativo', 'Rentab_5A_%'], ascending=[True, False], inplace=True)
        df_res.to_csv('comparacao_estrategias_5anos_detalhado.csv', index=False, sep=';', decimal=',')
        
        print("\n" + "="*145)
        print("📊 RANKING DAS MELHORES ESTRATÉGIAS - DETALHAMENTO ANO A ANO (Top 3)")
        print("="*145)
        
        melhores_para_dicionario = {}

        for ativo in self.dados.keys():
            df_ativo = df_res[df_res['Ativo'] == ativo].copy()
            if df_ativo.empty: continue

            # Extraindo os anos do primeiro resultado para criar o cabeçalho dinâmico
            a1_lbl = df_ativo.iloc[0]['Ano1_Lbl']
            a2_lbl = df_ativo.iloc[0]['Ano2_Lbl']
            a3_lbl = df_ativo.iloc[0]['Ano3_Lbl']
            a4_lbl = df_ativo.iloc[0]['Ano4_Lbl']
            a5_lbl = df_ativo.iloc[0]['Ano5_Lbl']

            print(f"\n🟢 ATIVO: {ativo}")
            print(f"{'Estratégia (Entrada -> Saída | Stop)':<43} | {'Total 5A':<9} | {'Média Anual':<11} | {a1_lbl:<7} | {a2_lbl:<7} | {a3_lbl:<7} | {a4_lbl:<7} | {a5_lbl:<7} | {'Win Rate':<8} | {'Aportes':<7} | {'Janela'}")
            print("-" * 145)
            
            for _, row in df_ativo.head(3).iterrows():
                estr = row['Estrategia_Config'][:42] 
                rent = f"{row['Rentab_5A_%']}%"
                cagr = f"{row['CAGR_%']}%"
                a1 = f"{row['Ano1_%']}%"
                a2 = f"{row['Ano2_%']}%"
                a3 = f"{row['Ano3_%']}%"
                a4 = f"{row['Ano4_%']}%"
                a5 = f"{row['Ano5_%']}%"
                wr = f"{row['Win_Rate_%']}%"
                aportes = row['Qtd_Aportes']
                janela = f"{row['Janela']} d"
                
                print(f"{estr:<43} | {rent:<9} | {cagr:<11} | {a1:<7} | {a2:<7} | {a3:<7} | {a4:<7} | {a5:<7} | {wr:<8} | {aportes:<7} | {janela}")
            
            melhor = df_ativo.iloc[0]
            melhores_para_dicionario[ativo] = {
                'Entrada': melhor['Entrada'],
                'Saida': melhor['Saida'],
                'Stop_Loss': melhor['Stop_Loss'],
                'Janela': int(melhor['Janela'])
            }

        print("\n" + "="*85)
        print("🏆 AS GRANDES VENCEDORAS 5 ANOS - DICIONÁRIO OTIMIZADO 🏆")
        print("="*85)
        print("estrategias_config = {")
        for k, v in melhores_para_dicionario.items():
            print(f"    '{k}': {v},")
        print("}")

if __name__ == "__main__":
    lista_ativos = [
        'PETR4.SA', 'ITUB4.SA', 'VALE3.SA', 'BPAC11.SA', 'WEGE3.SA', 
        'BBDC3.SA', 'AXIA3.SA', 'ITSA4.SA', 'BBAS3.SA', 'B3SA3.SA', 
        'RDOR3.SA', 'BBSE3.SA', 'BTC-USD', 'ETH-USD', 'GC=F'
    ]
    
    otimizador = OtimizadorEstrategias(
        ativos=lista_ativos, 
        capital_inicial=1000.0, 
        aporte_por_operacao=100.0
    )
    
    otimizador.preparar_dados()
    otimizador.executar_otimizacao()
    otimizador.exibir_relatorios_organizados()