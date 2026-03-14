import plotly.graph_objects as go
import pandas as pd

def gerar_tabela_metricas_html(nome, m):
    """Gera o HTML dos cards de métricas."""
    return f"""
    <div class="metrics-section">
        <h3 class="metrics-title">{nome}</h3>
        <div class="metrics-grid">
            <div class="metric-card">
                <h4>Performance</h4>
                <p>Retorno Total: <span>{m.get('Return', 0):.2f}%</span></p>
                <p>Retorno Anual: <span>{m.get('Annual_Return', 0):.2f}%</span></p>
                <p>Max Drawdown: <span style="color:red;">{m.get('Max_Drawdown', 0):.2f}%</span></p>
                <p>Volatilidade: <span>{m.get('Volatility', 0):.2f}%</span></p>
                <p>Índice Sharpe: <span>{m.get('Sharpe', 0):.2f}</span></p>
                <p>Índice Sortino: <span>{m.get('Sortino', 0):.2f}</span></p>
            </div>
            <div class="metric-card">
                <h4>Trading</h4>
                <p>Taxa de Acerto: <span>{m.get('Win_Rate', 0):.2f}%</span></p>
                <p>Fator de Lucro: <span>{m.get('Profit_Factor', 0):.2f}</span></p>
                <p>Média de Ganho: <span style="color:green;">${m.get('Avg_Win', 0):.2f}</span></p>
                <p>Média de Perda: <span style="color:red;">${m.get('Avg_Loss', 0):.2f}</span></p>
                <p>Total de Trades: <span>{m.get('Total_Trades', 0)}</span></p>
            </div>
            <div class="metric-card">
                <h4>Eficiência</h4>
                <p>Expectativa: <span>${m.get('Expectancy', 0):.2f}</span></p>
                <p>Risco/Retorno: <span>{m.get('Risk_Reward', 0):.2f}</span></p>
            </div>
        </div>
    </div>
    """

def salvar_grafico_carteira_dashboard(historico_diario_df, metricas_globais, metricas_ativos, ativos, nome_arquivo):
    
    # ---------------------------------------------------------
    # Gráfico 1: Carteira vs Benchmarks (LIMPO)
    # ---------------------------------------------------------
    fig1 = go.Figure()
    fig1.add_trace(go.Scatter(x=historico_diario_df['Data'], y=historico_diario_df['IBOV_Normalizado'], mode='lines', name='Ibovespa', line=dict(color='orange', dash='dash')))
    fig1.add_trace(go.Scatter(x=historico_diario_df['Data'], y=historico_diario_df['CDI_Normalizado'], mode='lines', name='CDI (14%)', line=dict(color='blue', dash='dot')))
    fig1.add_trace(go.Scatter(x=historico_diario_df['Data'], y=historico_diario_df['Patrimonio_Total'], mode='lines', name='Carteira Simulada', line=dict(color='black', width=3)))
    
    fig1.update_layout(title='Gráfico 1: Carteira Simulada vs Benchmarks (IBOV e CDI)', xaxis_title='Data', yaxis_title='Patrimônio ($)', template='plotly_white', hovermode='x unified')
    html_fig1 = fig1.to_html(full_html=False, include_plotlyjs='cdn')

    # ---------------------------------------------------------
    # Gráfico 2: Seletor Interativo (Buy & Hold vs Estratégia)
    # ---------------------------------------------------------
    fig2 = go.Figure()
    botoes_dropdown = []
    
    ativos_validos = [a for a in ativos if f'BH_{a}' in historico_diario_df.columns]
    
    for i, ativo in enumerate(ativos_validos):
        col_bh = f'BH_{ativo}'
        col_eq = f'Estrategia_Eq_{ativo}'
        
        # Apenas o primeiro ativo começa visível
        is_visible = (i == 0)
        
        fig2.add_trace(go.Scatter(x=historico_diario_df['Data'], y=historico_diario_df[col_bh], mode='lines', name=f'B&H {ativo}', visible=is_visible, line=dict(color='gray', dash='dash')))
        fig2.add_trace(go.Scatter(x=historico_diario_df['Data'], y=historico_diario_df[col_eq], mode='lines', name=f'Estratégia {ativo}', visible=is_visible, line=dict(color='green', width=2)))

    # Criar a lógica dos botões do seletor
    for i, ativo in enumerate(ativos_validos):
        # Cria uma lista de False para todas as linhas
        visibilidade = [False] * (len(ativos_validos) * 2)
        # Liga apenas o B&H e a Estratégia do ativo selecionado
        visibilidade[2*i] = True
        visibilidade[2*i + 1] = True
        
        botao = dict(label=ativo, method="update", args=[{"visible": visibilidade}, {"title": f"Comparação Individual: Buy & Hold vs Estratégia ({ativo})"}])
        botoes_dropdown.append(botao)

    fig2.update_layout(
        updatemenus=[dict(active=0, buttons=botoes_dropdown, x=0.01, xanchor="left", y=1.15, yanchor="top", bgcolor="white", bordercolor="black")],
        title=f"Comparação Individual: Buy & Hold vs Estratégia ({ativos_validos[0] if ativos_validos else ''})",
        xaxis_title="Data", yaxis_title="Capital Alocado ($)", template="plotly_white", hovermode="x unified",
        margin=dict(t=100) # Espaço extra em cima para o menu
    )
    html_fig2 = fig2.to_html(full_html=False, include_plotlyjs=False)

    # ---------------------------------------------------------
    # Gráfico 3: Comparação de Todas as Estratégias Simuladas
    # ---------------------------------------------------------
    fig3 = go.Figure()
    for ativo in ativos_validos:
        col = f'Estrategia_Eq_{ativo}'
        fig3.add_trace(go.Scatter(x=historico_diario_df['Data'], y=historico_diario_df[col], mode='lines', name=f'{ativo}'))
            
    fig3.update_layout(title='Gráfico 3: Competição de Rentabilidade (Apenas Estratégias)', xaxis_title='Data', yaxis_title='Capital ($)', template='plotly_white', hovermode='x unified')
    html_fig3 = fig3.to_html(full_html=False, include_plotlyjs=False)

    # ---------------------------------------------------------
    # HTML Final
    # ---------------------------------------------------------
    html_metricas = gerar_tabela_metricas_html("Carteira Global Simulada", metricas_globais)
    for ativo in ativos_validos:
        if ativo in metricas_ativos:
            html_metricas += gerar_tabela_metricas_html(f"Ativo: {ativo}", metricas_ativos[ativo])

    html_completo = f"""
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
        <meta charset="UTF-8">
        <title>Dashboard Quantitativo</title>
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; background-color: #f4f6f9; color: #333; margin:0; }}
            .container {{ max-width: 1400px; margin: 0 auto; padding: 20px; }}
            .grafico-box {{ background: white; padding: 10px; margin-bottom: 30px; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); position: relative; z-index: 1; }}
            h1 {{ text-align: center; color: #2c3e50; }}
            .metrics-section {{ background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; border-left: 5px solid #2c3e50; box-shadow: 0 4px 6px rgba(0,0,0,0.05); }}
            .metrics-title {{ margin-top: 0; color: #2c3e50; border-bottom: 1px solid #eee; padding-bottom: 10px; }}
            .metrics-grid {{ display: flex; gap: 20px; flex-wrap: wrap; }}
            .metric-card {{ flex: 1; min-width: 250px; }}
            .metric-card h4 {{ color: #7f8c8d; margin-bottom: 10px; text-transform: uppercase; font-size: 14px; border-bottom: 1px solid #eee; padding-bottom: 5px; }}
            .metric-card p {{ margin: 5px 0; font-size: 14px; display: flex; justify-content: space-between; font-weight: bold; color: #555; }}
            .metric-card span {{ font-weight: normal; color: #000; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>📊 Dashboard Multi-Ativos</h1>
            <div class="grafico-box">{html_fig1}</div>
            <div class="grafico-box" style="z-index: 2;">{html_fig2}</div>
            <div class="grafico-box">{html_fig3}</div>
            <h2>Relatório de Performance e Eficiência</h2>
            {html_metricas}
        </div>
    </body>
    </html>
    """
    with open(nome_arquivo, 'w', encoding='utf-8') as f:
        f.write(html_completo)
    print(f"Dashboard gerado com sucesso: {nome_arquivo}")

def salvar_grafico_ativo(df, historico_trades, ativo, stats, nome_arquivo):
    # (Mantém exatamente igual à versão anterior, sem alterações nesta função)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df.index, y=df['Close'], mode='lines', name='Preço', line=dict(color='black', width=1)))
    fig.add_trace(go.Scatter(x=df.index, y=df['Media_Valor'], mode='lines', name='Média do Valor', line=dict(color='blue', dash='dot')))
    fig.add_trace(go.Scatter(x=df.index, y=df['Upper_Volatility'], mode='lines', name='Upper Volatility', line=dict(color='red')))
    fig.add_trace(go.Scatter(x=df.index, y=df['Down_Volatility'], mode='lines', name='Down Volatility', line=dict(color='green')))
    
    trades_ativo = pd.DataFrame()
    if not historico_trades.empty:
        trades_ativo = historico_trades[historico_trades['Ativo'] == ativo]
        if not trades_ativo.empty:
            fig.add_trace(go.Scatter(x=trades_ativo['Data_Entrada'], y=trades_ativo['Preco_Entrada'], mode='markers', name='Compra', marker=dict(color='cyan', size=12, symbol='triangle-up', line=dict(color='black', width=1))))
            fig.add_trace(go.Scatter(x=trades_ativo['Data_Saida'], y=trades_ativo['Preco_Saida'], mode='markers', name='Venda', marker=dict(color='magenta', size=12, symbol='triangle-down', line=dict(color='black', width=1))))

    fig.update_layout(title=f'Operações - {ativo}', xaxis_title='Data', yaxis_title='Preço', template='plotly_white', hovermode='x unified')
    grafico_html = fig.to_html(full_html=False, include_plotlyjs='cdn')
    
    if not trades_ativo.empty:
        cols = ['Data_Entrada', 'Data_Saida', 'Dias_Posicionado', 'Preco_Entrada', 'Preco_Saida', 'Gatilho', 'Saida', 'Retorno_Pct', 'Retorno_Abs']
        tabela_html = trades_ativo[cols].to_html(index=False)
    else:
        tabela_html = "<p>Nenhuma operação.</p>"

    html_completo = f"<!DOCTYPE html><html lang='pt-BR'><head><meta charset='UTF-8'><title>{ativo}</title></head><body style='font-family: sans-serif;'><div style='height: 75vh;'>{grafico_html}</div><div style='padding: 20px;'><h3>Detalhes das Operações</h3>{tabela_html}</div></body></html>"
    with open(nome_arquivo, 'w', encoding='utf-8') as f:
        f.write(html_completo)