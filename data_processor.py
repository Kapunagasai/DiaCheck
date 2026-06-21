import pandas as pd
import numpy as np
import warnings
import os
import requests
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.experimental import enable_iterative_imputer
from sklearn.impute import IterativeImputer
from sklearn.neighbors import NearestNeighbors

try:
    from groq import Groq
    HAS_GROQ = True
except ImportError:
    HAS_GROQ = False

# Simple .env loader
def load_env():
    env_path = 'Diabetes_Final_System/.env' if os.path.exists('Diabetes_Final_System/.env') else '.env'
    if os.path.exists(env_path):
        with open(env_path, 'r') as f:
            for line in f:
                if '=' in line:
                    parts = line.strip().split('=', 1)
                    if len(parts) == 2:
                        key, val = parts
                        os.environ[key.replace('"', '').strip()] = val.replace('"', '').strip()

load_env()
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

class DiabetesExplainer:
    """Analyzes model output and patient data to provide 'Reasons' for prediction via Groq AI."""
    
    def __init__(self, reference_means):
        self.reference_means = reference_means
        self.client = Groq(api_key=GROQ_API_KEY) if (HAS_GROQ and GROQ_API_KEY) else None
        self.factors_list = ['Glucose', 'BMI', 'Age', 'Insulin', 'BloodPressure', 'SkinThickness', 'Pregnancies', 'DiabetesPedigreeFunction']

    def get_top_factors(self, input_data):
        """Identifies which features are most 'at risk' compared to the average."""
        impacts = []
        for col in self.factors_list:
            val = input_data[col]
            mean = self.reference_means[col]
            perc_diff = (val - mean) / (mean + 1e-6)
            if perc_diff > 0.1: # Significant increase or variation
                impacts.append((col, perc_diff, val))
        
        impacts.sort(key=lambda x: x[1], reverse=True)
        return impacts[:3]

    def generate_explanation(self, prediction, probability, top_factors, input_data):
        """Generates a clinical explanation using Groq SDK (Llama 3)."""
        result_str = "POSSIBLE DIABETIC" if prediction == 1 else "NON-DIABETIC"
        
        # Ensure key factors are included for LLM context
        all_factors = top_factors.copy()
        if not any(f[0] == 'Insulin' for f in all_factors):
            all_factors.append(('Insulin', 0.0, input_data['Insulin']))
        if not any(f[0] == 'Glucose' for f in all_factors):
            all_factors.append(('Glucose', 0.0, input_data['Glucose']))

        if self.client:
            try:
                # Optimized prompt with precautions and tips based on risk
                prompt = (
                    f"As a medical analyst, explain this diabetes diagnosis: {result_str} (Risk Probability: {probability*100:.1f}%). "
                    f"Patient Clinical Factors: {[(f[0], f[2]) for f in all_factors]}. "
                    f"\n\nInstructions:"
                    f"\n1. Provide a professional summary of why this result was reached."
                    f"\n2. If the user is flagged as {result_str} (High Risk), suggest specific medical precautions "
                    f"regarding food intake (e.g., low glycemic index) and exercise to prevent or manage diabetes."
                    f"\n3. If the user is flagged as NON-DIABETIC (Low Risk), provide preventative health tips and "
                    f"lifestyle adjustments to maintain low risk."
                    f"\n4. Keep the response professional, concise, and structured in 1-2 short paragraphs."
                )
                
                completion = self.client.chat.completions.create(
                    model="llama-3.3-70b-versatile",
                    messages=[
                        {"role": "system", "content": "You are a specialized medical diagnostic assistant focused on diabetes prevention and management."},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=350,
                    temperature=0.4
                )
                return completion.choices[0].message.content.strip()
            except Exception as e:
                return f"Explanation currently unavailable via Groq AI. (Technical Detail: {str(e)})"
        
        return "Groq API key missing. Automatic AI reasoning is disabled. Please configure GROQ_API_KEY in .env."

class DiabetesDataProcessor:
    """Handles 2-Step Hybrid Imputation: Regression + Weighted KNN + Feature Engineering."""
    
    def __init__(self, k_neighbors=7):
        self.k = k_neighbors
        self.invalid_cols = ['Glucose', 'BloodPressure', 'SkinThickness', 'Insulin', 'BMI']
        self.feature_weights = {
            'Glucose': 5.0, 'BMI': 3.0, 'Age': 2.0, 'DiabetesPedigreeFunction': 1.6,
            'Insulin': 1.0, 'BloodPressure': 1.0, 'SkinThickness': 0.8, 'Pregnancies': 1.0
        }
        self.scaler = StandardScaler()
        self.base_scaler = StandardScaler() # Dedicated scaler for original 8 features
        self.regressors = {}
        self.nn_models = {} # Per-class NN models
        self.reference_df = None
        self.reference_y = None

    def fit(self, df):
        """Learns imputation patterns from training data."""
        X_raw = df.drop('Outcome', axis=1)
        y_raw = df['Outcome']
        
        # 1. Zero to NaN
        X_clean = X_raw.copy()
        X_clean[self.invalid_cols] = X_clean[self.invalid_cols].replace(0, np.nan)
        
        # 2. Step A: Regression Imputation (Insulin, SkinThickness)
        features_to_regress = ['SkinThickness', 'Insulin']
        for col in features_to_regress:
            not_null_idx = X_clean[col].notnull()
            it = IterativeImputer(random_state=42, max_iter=5)
            X_tmp = pd.DataFrame(it.fit_transform(X_clean), columns=X_raw.columns)
            
            reg = ExtraTreesRegressor(n_estimators=100, random_state=42)
            reg.fit(X_tmp.loc[not_null_idx].drop(col, axis=1), X_clean.loc[not_null_idx, col])
            self.regressors[col] = reg
            
            # Fill NaNs in reference so we can fit KNN
            miss_idx = X_clean[col].isnull()
            if miss_idx.any():
                X_clean.loc[miss_idx, col] = reg.predict(X_tmp.loc[miss_idx].drop(col, axis=1))

        # 3. Step B: Weighted KNN Setup (Glucose, BP, BMI)
        weights_arr = np.array([self.feature_weights.get(c, 1.0) for c in X_raw.columns])
        it2 = IterativeImputer(random_state=42, max_iter=5)
        X_base_filled = pd.DataFrame(it2.fit_transform(X_clean), columns=X_raw.columns)
        
        # Store scaled base for KNN search — use dedicated base_scaler
        self.base_scaler = StandardScaler()
        X_scaled_base = self.base_scaler.fit_transform(X_base_filled) * np.sqrt(weights_arr)
        X_vals = X_clean.values
        
        for label in y_raw.unique():
            cls_idx = np.where(y_raw == label)[0]
            if len(cls_idx) > self.k:
                nn = NearestNeighbors(n_neighbors=self.k+1, metric='euclidean')
                nn.fit(X_scaled_base[cls_idx])
                self.nn_models[label] = (nn, cls_idx, X_clean.iloc[cls_idx].values)
                
                # ACTUAL FILLING: Impute missing values within this specific class
                for col_name in ['Glucose', 'BloodPressure', 'BMI']:
                    col_idx = X_raw.columns.get_loc(col_name)
                    miss_cls_idx = np.where(np.isnan(X_vals[cls_idx, col_idx]))[0]
                    
                    if len(miss_cls_idx) > 0:
                        dists, neighbors = nn.kneighbors(X_scaled_base[cls_idx[miss_cls_idx]])
                        for local_i, (d, n) in enumerate(zip(dists, neighbors)):
                            ref_vals = X_vals[cls_idx[n], col_idx]
                            valid = (d > 1e-9) & (~np.isnan(ref_vals))
                            if np.any(valid):
                                w = 1.0 / (d[valid] + 1e-8)
                                X_vals[cls_idx[miss_cls_idx][local_i], col_idx] = np.sum(w * ref_vals[valid]) / np.sum(w)

        # Update X_clean with class-imputed values
        X_clean.iloc[:, :] = X_vals
        self.reference_df = X_clean
        self.reference_y = y_raw
        return X_clean, y_raw

    def transform_input(self, input_df):
        """Applies learned hybrid imputation to new/test data."""
        X = input_df.copy()
        X[self.invalid_cols] = X[self.invalid_cols].replace(0, np.nan)
        
        # Step A: Regression
        for col, reg in self.regressors.items():
            if pd.isna(X[col].iloc[0]):
                it = IterativeImputer(random_state=42)
                ctx = pd.concat([self.reference_df, X]).drop(col, axis=1)
                X_ctx = pd.DataFrame(it.fit_transform(ctx), columns=ctx.columns).iloc[-1:]
                X.loc[:, col] = reg.predict(X_ctx)

        # Step B: Weighted KNN (Fallback/Smoothing)
        weights_arr = np.array([self.feature_weights.get(c, 1.0) for c in X.columns])
        X_filled = X.fillna(self.reference_df.mean())
        
        # Transform for KNN (using dedicated BASE scaler)
        X_scaled = self.base_scaler.transform(X_filled) * np.sqrt(weights_arr)
        
        for col_name in ['Glucose', 'BloodPressure', 'BMI']:
            if pd.isna(X[col_name].iloc[0]):
                nn_all = NearestNeighbors(n_neighbors=self.k, metric='euclidean')
                nn_all.fit(self.base_scaler.transform(self.reference_df.fillna(self.reference_df.mean())) * np.sqrt(weights_arr))
                dists, neighbors = nn_all.kneighbors(X_scaled)
                
                ref_vals = self.reference_df[col_name].iloc[neighbors[0]].values
                valid = (~np.isnan(ref_vals))
                if np.any(valid):
                    w = 1.0 / (dists[0][valid] + 1e-8)
                    X.loc[:, col_name] = np.sum(w * ref_vals[valid]) / np.sum(w)

        # Final Cleanup & Feature Engineering
        X = X.fillna(self.reference_df.mean())
        X['Glucose_BMI'] = X['Glucose'] * X['BMI']
        X['HOMA'] = (X['Glucose'] * X['Insulin']) / 405
        X['Age_sq'] = X['Age'] ** 2
        
        # Ensure column order matches reference (which now has 11 features)
        full_cols = list(self.reference_df.columns) + ['Glucose_BMI', 'HOMA', 'Age_sq']
        X = X[full_cols]
        
        # Re-fit scaler for full features if needed, or use stored
        return X # Returning DF for model engine to scale
