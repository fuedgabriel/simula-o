import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import visualization as viz

class SimuladorMultiAtivos:
    def __init__(self, ativos, capital_inicial, aporte_por_operacao, config_estrategias):
        self.ativos = ativos
        self.capital_inicial = capital_inicial
        self.capital_atual = capital_inicial
        self.aporte = aporte_por_operacao
        self.config = config_estrategias
        
        self.dados = {}
        self.dados_ibov = None
        self.trades_abertos = []
        self.historico_trades = []
        self.oportunidades_perdidas = 0
        self.historico_diario = [] 
        
        self.lucro_realizado_por_ativo = {ativo: 0.0 for ativo in ativos}
        self.metricas_globais = {}
        self.metricas_ativos = {}

    def preparar_dados(self):
        print("Baixando dados... Isso pode demorar alguns segundos.")
        hoje = datetime.today()
        inicio = hoje - timedelta(days=500)
        
        df_ibov = yf.download('^BVSP', start=inicio, end=hoje, progress=False)
        if isinstance(df_ibov.columns, pd.MultiIndex):
            df_ibov.columns = df_ibov.columns.droplevel(1)
        self.dados_ibov = df_ibov['Close'].dropna()
        
        for ativo in self.ativos:
            try:
                df = yf.download(ativo, start=inicio, end=hoje, progress=False)
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.droplevel(1)
                
                if df.empty:
                    print(f"Aviso: Dados não encontrados para {ativo}.")
                    continue

                df['Media_Minima'] = df['Low'].rolling(63).mean()
                df['Media_Maxima'] = df['High'].rolling(63).mean()
                df['Media_Valor'] = df['Close'].rolling(63).mean()
                
                # Volatilidade de 90 dias conforme pedido
                retornos = df['Close'].pct_change(fill_method=None)
                df['Kairi_Index'] = (retornos.rolling(90).std() * np.sqrt(252)) / 2
                
                df['Upper_Volatility'] = df['Media_Valor'] * (1 + df['Kairi_Index'])
                df['Down_Volatility'] = df['Media_Valor'] * (1 - df['Kairi_Index'])
                
                tr = pd.concat([df['High']-df['Low'], np.abs(df['High']-df['Close'].shift()), np.abs(df['Low']-df['Close'].shift())], axis=1).max(axis=1)
                df['ATR'] = tr.rolling(63).mean()
                df['Std_Dev'] = df['Close'].rolling(63).std()
                
                self.dados[ativo] = df.dropna()
            except Exception as e:
                print(f"Erro ao processar {ativo}: {e}")
        
        self.ativos = list(self.dados.keys())

    def executar_simulacao(self):
        print("Calculando simulação cronológica...")
        if not self.dados: return
        todas_datas = pd.concat([df['Close'] for df in self.dados.values()], axis=1).dropna().index
        
        ibov_base = None
        cdi_acumulado = self.capital_inicial
        taxa_diaria_cdi = (1 + 0.14) ** (1/252) - 1  # 14% a.a.
        
        precos_base_bh = {ativo: None for ativo in self.ativos}
        
        for data in todas_datas:
            # 1. Fechar trades
            trades_para_fechar = []
            for trade in self.trades_abertos:
                ativo = trade['Ativo']
                df = self.dados[ativo]
                if data not in df.index: continue
                    
                preco_atual = df.loc[data, 'Close']
                if preco_atual <= trade['Stop_Loss']:
                    self._fechar_trade(trade, data, preco_atual, "Stop Loss")
                    trades_para_fechar.append(trade)
                    continue
                
                alvo = df.loc[data, trade['Regra_Saida']]
                if preco_atual >= alvo:
                    self._fechar_trade(trade, data, preco_atual, trade['Regra_Saida'])
                    trades_para_fechar.append(trade)
            
            for t in trades_para_fechar: self.trades_abertos.remove(t)
                
            # 2. Abrir trades
            for ativo in self.ativos:
                df = self.dados[ativo]
                if data not in df.index: continue
                    
                cfg = self.config[ativo]
                preco_atual = df.loc[data, 'Close']
                
                sinal = (cfg['Entrada'] == 'Media_Minima' and preco_atual < df.loc[data, 'Media_Minima']) or \
                        (cfg['Entrada'] == 'Down_Volatility' and preco_atual < df.loc[data, 'Down_Volatility'])
                    
                if sinal:
                    if self.capital_atual >= self.aporte:
                        sl = preco_atual - (df.loc[data, 'ATR'] * 2) if cfg['Stop_Loss'] == 'ATR' else preco_atual - (df.loc[data, 'Std_Dev'] * 3)
                        self.trades_abertos.append({'Ativo': ativo, 'Data_Entrada': data, 'Preco_Entrada': preco_atual, 'Stop_Loss': sl, 'Regra_Entrada': cfg['Entrada'], 'Regra_Saida': cfg['Saida']})
                        self.capital_atual -= self.aporte
                    else:
                        self.oportunidades_perdidas += 1

            # 3. Log Diário e Benchmarks
            linha_diaria = {'Data': data}
            patrimonio_total = self.capital_atual
            
            for ativo in self.ativos:
                # Capital Alocado na Estratégia do Ativo
                valor_posicoes = sum([(self.aporte / t['Preco_Entrada']) * self.dados[ativo].loc[data, 'Close'] for t in self.trades_abertos if t['Ativo'] == ativo and data in self.dados[ativo].index])
                linha_diaria[f'Estrategia_Eq_{ativo}'] = self.aporte + self.lucro_realizado_por_ativo[ativo] + (valor_posicoes - (len([t for t in self.trades_abertos if t['Ativo'] == ativo]) * self.aporte))
                patrimonio_total += valor_posicoes
                
                # Buy & Hold (Proporcional ao capital inicial dividido pelo número de ativos para comparação justa)
                if data in self.dados[ativo].index:
                    preco = self.dados[ativo].loc[data, 'Close']
                    if precos_base_bh[ativo] is None: precos_base_bh[ativo] = preco
                    alocacao_inicial_bh = self.capital_inicial / len(self.ativos)
                    linha_diaria[f'BH_{ativo}'] = alocacao_inicial_bh * (preco / precos_base_bh[ativo])
                else:
                    linha_diaria[f'BH_{ativo}'] = self.historico_diario[-1][f'BH_{ativo}'] if self.historico_diario else 0
            
            linha_diaria['Patrimonio_Total'] = patrimonio_total
            
            # IBOV e CDI
            if data in self.dados_ibov.index:
                if ibov_base is None: ibov_base = self.dados_ibov.loc[data]
                linha_diaria['IBOV_Normalizado'] = self.capital_inicial * (self.dados_ibov.loc[data] / ibov_base)
            else:
                linha_diaria['IBOV_Normalizado'] = self.historico_diario[-1]['IBOV_Normalizado'] if self.historico_diario else self.capital_inicial
                
            cdi_acumulado *= (1 + taxa_diaria_cdi)
            linha_diaria['CDI_Normalizado'] = cdi_acumulado

            self.historico_diario.append(linha_diaria)

    def _fechar_trade(self, trade, data, preco, motivo):
        retorno_pct = (preco - trade['Preco_Entrada']) / trade['Preco_Entrada']
        retorno_abs = retorno_pct * self.aporte
        self.lucro_realizado_por_ativo[trade['Ativo']] += retorno_abs
        
        self.historico_trades.append({
            'Ativo': trade['Ativo'],
            'Data_Entrada': trade['Data_Entrada'].strftime('%Y-%m-%d'),
            'Data_Saida': data.strftime('%Y-%m-%d'),
            'Dias_Posicionado': (data - trade['Data_Entrada']).days,
            'Preco_Entrada': trade['Preco_Entrada'],
            'Preco_Saida': preco,
            'Gatilho': trade['Regra_Entrada'],
            'Saida': motivo,
            'Retorno_Pct': retorno_pct * 100,
            'Retorno_Abs': retorno_abs
        })
        self.capital_atual += (self.aporte + retorno_abs)

    def _calcular_metricas(self, serie_capital, df_trades, capital_inicial):
        """Calcula Performance, Trading e Eficiência."""
        if df_trades.empty or len(serie_capital) < 2:
            return {}
        
        # 1. Performance
        retorno_total = ((serie_capital.iloc[-1] - capital_inicial) / capital_inicial) * 100
        picos = serie_capital.cummax()
        drawdowns = ((serie_capital - picos) / picos) * 100
        max_drawdown = drawdowns.min()
        
        retornos_diarios = serie_capital.pct_change().dropna()
        volatilidade = retornos_diarios.std() * np.sqrt(252) * 100
        
        taxa_livre_risco = 0.14 # 14% a.a
        sharpe = ( (retorno_total/100) - taxa_livre_risco ) / (volatilidade/100) if volatilidade != 0 else 0
        
        downside_returns = retornos_diarios[retornos_diarios < 0]
        downside_vol = downside_returns.std() * np.sqrt(252) * 100
        sortino = ( (retorno_total/100) - taxa_livre_risco ) / (downside_vol/100) if downside_vol != 0 else 0
        
        # 2. Trading
        ganhos = df_trades[df_trades['Retorno_Abs'] > 0]['Retorno_Abs']
        perdas = df_trades[df_trades['Retorno_Abs'] <= 0]['Retorno_Abs']
        
        win_rate = (len(ganhos) / len(df_trades)) * 100 if len(df_trades) > 0 else 0
        avg_win = ganhos.mean() if not ganhos.empty else 0
        avg_loss = perdas.mean() if not perdas.empty else 0
        
        gross_profit = ganhos.sum()
        gross_loss = abs(perdas.sum())
        profit_factor = (gross_profit / gross_loss) if gross_loss != 0 else float('inf')
        
        # 3. Eficiência
        expectancy = ((win_rate/100) * avg_win) + (((100-win_rate)/100) * avg_loss)
        risk_reward = avg_win / abs(avg_loss) if avg_loss != 0 else float('inf')

        return {
            'Return': retorno_total,
            'Annual_Return': retorno_total, # Pois estamos rodando exatamente 1 ano
            'Max_Drawdown': max_drawdown,
            'Volatility': volatilidade,
            'Sharpe': sharpe,
            'Sortino': sortino,
            'Win_Rate': win_rate,
            'Profit_Factor': profit_factor,
            'Avg_Win': avg_win,
            'Avg_Loss': avg_loss,
            'Total_Trades': len(df_trades),
            'Expectancy': expectancy,
            'Risk_Reward': risk_reward
        }

    def gerar_relatorios(self):
        df_trades = pd.DataFrame(self.historico_trades)
        df_diario = pd.DataFrame(self.historico_diario)
        
        if df_diario.empty: return None, None
        
        # Métricas Globais da Carteira
        self.metricas_globais = self._calcular_metricas(df_diario['Patrimonio_Total'], df_trades, self.capital_inicial)
        
        # Métricas por Ativo
        for ativo in self.ativos:
            trades_ativo = df_trades[df_trades['Ativo'] == ativo] if not df_trades.empty else pd.DataFrame()
            if not trades_ativo.empty:
                self.metricas_ativos[ativo] = self._calcular_metricas(df_diario[f'Estrategia_Eq_{ativo}'], trades_ativo, self.aporte)

        return df_trades, df_diario

# ==========================================
# CONFIGURAÇÃO E EXECUÇÃO
# ==========================================
if __name__ == "__main__":
    
    lista_ativos = [
        'PETR4.SA', 'ITUB4.SA', 'VALE3.SA', 'BPAC11.SA', 'WEGE3.SA', 
        'BBDC3.SA', 'AXIA3.SA', 'ITSA4.SA', 'BBAS3.SA', 'B3SA3.SA', 
        'RDOR3.SA', 'BBSE3.SA', 'BTC-USD', 'ETH-USD', 'GC=F'
    ]
    
    # Configuração 100% Personalizada, sem uso de laço de repetição (for)
    estrategias_config = {
        'PETR4.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': 'ATR'},
        'ITUB4.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': '3SD'},
        'VALE3.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima',  'Stop_Loss': 'ATR'},
        'BPAC11.SA': {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima',  'Stop_Loss': '3SD'},
        'WEGE3.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': 'ATR'},
        'BBDC3.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': 'ATR'},
        'AXIA3.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': '3SD'},
        'ITSA4.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': 'ATR'},
        'BBAS3.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima',  'Stop_Loss': 'ATR'},
        'B3SA3.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima',  'Stop_Loss': '3SD'},
        'RDOR3.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': 'ATR'},
        'BBSE3.SA':  {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': '3SD'},
        'BTC-USD':   {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': '3SD'},
        'ETH-USD':   {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': '3SD'},
        'GC=F':      {'Entrada': 'Media_Minima', 'Saida': 'Media_Maxima', 'Stop_Loss': 'ATR'}  
    }
    
    simulador = SimuladorMultiAtivos(
        ativos=lista_ativos,
        capital_inicial=100000.0,
        aporte_por_operacao=5000.0,
        config_estrategias=estrategias_config
    )

    simulador.preparar_dados()
    simulador.executar_simulacao()
    log_trades, historico_diario = simulador.gerar_relatorios()
    
    if log_trades is not None:
        print("\n💾 SALVANDO DASHBOARD...")
        
        # Gera a página mestra com os três gráficos e as tabelas
        viz.salvar_grafico_carteira_dashboard(
            historico_diario, 
            simulador.metricas_globais, 
            simulador.metricas_ativos, 
            simulador.ativos, 
            'dashboard_carteira_completo.html'
        )
        
        # Gera os logs de cada ativo separado
        for ativo in simulador.ativos:
            viz.salvar_grafico_ativo(
                simulador.dados[ativo], 
                log_trades, 
                ativo, 
                {}, 
                f'relatorio_{ativo.replace("=","")}.html'
            )