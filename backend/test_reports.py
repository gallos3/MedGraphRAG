import json
from simulation.runtime_engine import SimulationRuntime
from simulation.reporting import ReportGenerator

def simulate_path(path_name, options_list):
    print(f'\n--- RUNNING PATH: {path_name} ---')
    runtime = SimulationRuntime('simulation/scenarios/approved/sample_stemi.json')
    
    for opt in options_list:
        if runtime.state.current_node == 'END': break
        runtime.select_option(opt)
        
    export = runtime.export_session()
    report = ReportGenerator.generate_trainee_report(export)
    
    with open(f'{path_name}_report.json', 'w') as f:
        json.dump(report, f, indent=2)
    
    with open(f'{path_name}_audit.json', 'w') as f:
        json.dump(export['session_data']['audit_log'], f, indent=2)
        
    print(f'Finished {path_name} with score {report["overall_score"]} (Pass: {report["pass"]})')
    print('Patient Outcome:', report["patient_outcome"]["final_outcome"])
    return report

success_opts = ['A', 'A', 'A', 'A', 'A', 'A']
fail_opts = ['B', 'D', 'C', 'B', 'C', 'A']

simulate_path('success', success_opts)
simulate_path('failed', fail_opts)
