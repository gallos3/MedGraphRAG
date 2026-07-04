import numpy as np

def generate_ecg_wave(heart_rate=70, duration_seconds=5, sampling_rate=100, pattern="normal"):
    """
    Generates a synthetic ECG-like waveform data.
    pattern: "normal", "tachycardia", "st_elevation", "st_depression"
    """
    t = np.linspace(0, duration_seconds, duration_seconds * sampling_rate)
    
    # Base heart rate frequency
    freq = heart_rate / 60.0
    
    # Create a basic P-QRS-T complex pattern
    # Simplified version using Gaussian pulses
    def p_wave(t_pos): return 0.1 * np.exp(-((t_pos - 0.2)**2) / (2 * 0.02**2))
    def q_wave(t_pos): return -0.05 * np.exp(-((t_pos - 0.35)**2) / (2 * 0.005**2))
    def qrs_complex(t_pos): return 1.0 * np.exp(-((t_pos - 0.4)**2) / (2 * 0.01**2))
    def s_wave(t_pos): return -0.2 * np.exp(-((t_pos - 0.45)**2) / (2 * 0.01**2))
    def t_wave(t_pos, st_offset=0): 
        width = 0.05
        amp = 0.2
        if "elevation" in pattern:
            st_offset = 0.3
        elif "depression" in pattern:
            st_offset = -0.2
        
        # T wave
        tw = amp * np.exp(-((t_pos - 0.7)**2) / (2 * width**2))
        # ST segment shift
        st = st_offset * np.exp(-((t_pos - 0.55)**2) / (2 * 0.05**2))
        return tw + st

    ecg = np.zeros_like(t)
    period = 1.0 / freq
    
    for i in range(int(duration_seconds * freq) + 1):
        offset = i * period
        mask = (t >= offset) & (t < offset + period)
        t_relative = t[mask] - offset
        
        if len(t_relative) > 0:
            ecg[mask] = p_wave(t_relative) + q_wave(t_relative) + qrs_complex(t_relative) + s_wave(t_relative) + t_wave(t_relative)

    # Add a bit of noise
    noise = np.random.normal(0, 0.02, len(t))
    ecg += noise
    
    # Format for recharts: [{"time": 0.01, "value": 0.5}, ...]
    data = [{"time": round(float(t[i]), 2), "value": round(float(ecg[i]), 3)} for i in range(len(t))]
    return data
