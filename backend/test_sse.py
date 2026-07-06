import os, time, sys, json
sys.path.append(os.getcwd())
os.environ['SIMULATION_MODE'] = 'graph'

from server import app
client = app.test_client()

question = 'Δωσε μου προσομοιωση για οξύ έμφραγμα μυοκαρδίου'
payload = {
    'question': question,
    'history': [],
    'from_voice': False,
    'webSearch': False
}

print('--- LATENCY AND SSE MEASUREMENT ---')
t_start = time.time()
print(f'Start Time: {t_start}')

response = client.post('/ask_stream', json=payload)

t_first_token = None
t_final_token = None
t_sim_node = None

idx = 0
for line in response.response:
    if line:
        line_str = line.decode('utf-8')
        t_now = time.time()
        
        if line_str.startswith('data: '):
            try:
                data_json = json.loads(line_str[6:])
                event_type = data_json.get('type')
                
                if event_type == 'token':
                    if t_first_token is None:
                        t_first_token = t_now
                    t_final_token = t_now
                    content = data_json.get('content', '')
                    print(f'[{t_now - t_start:.2f}s] TOKEN: {repr(content)}')
                
                elif event_type == 'action':
                    action_type = data_json.get('data', {}).get('action')
                    if action_type == 'simulation_node':
                        t_sim_node = t_now
                        print(f'[{t_now - t_start:.2f}s] ACTION: simulation_node')
                        narrative = data_json.get('data', {}).get('narrative')
                        text = data_json.get('data', {}).get('text')
                        options = list(data_json.get('data', {}).get('options', {}).keys())
                        print(f'  - narrative: {repr(narrative)}')
                        print(f'  - text: {repr(text)}')
                        print(f'  - options keys: {options}')
                    else:
                        print(f'[{t_now - t_start:.2f}s] ACTION: {action_type}')
                
                elif event_type == 'start':
                    intent = data_json.get('intent')
                    print(f'[{t_now - t_start:.2f}s] START: intent={intent}')
                    
                elif event_type == 'end':
                    print(f'[{t_now - t_start:.2f}s] END')
            except Exception as e:
                pass

t_end = time.time()

print('\n--- TIMING RESULTS ---')
print(f'Time to first token: {(t_first_token - t_start) if t_first_token else 0:.2f}s')
print(f'Time to final token: {(t_final_token - t_start) if t_final_token else 0:.2f}s')
print(f'Time to simulation_node: {(t_sim_node - t_start) if t_sim_node else 0:.2f}s')
print(f'Total Time: {t_end - t_start:.2f}s')
