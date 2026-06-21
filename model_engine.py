import pandas as pd
import numpy as np
import xgboost as xgb
import os
from sklearn.ensemble import RandomForestClassifier, ExtraTreesClassifier, VotingClassifier
from imblearn.combine import SMOTEENN
from data_processor import DiabetesDataProcessor, DiabetesExplainer

class DiabetesPredictor:
    """inference engine using researched Top-3 Ensemble (XGB + ETC + RF) & SMOTEENN."""
    
    def __init__(self):
        self.processor = DiabetesDataProcessor()
        self.explainer = None
        self.ensemble = None
        
    def train(self, csv_path):
        """Train the ensemble with SMOTEENN and researched parameters."""
        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"Dataset not found at {csv_path}")
            
        df = pd.read_csv(csv_path)
        
        # 1. Hybrid Imputation (Regression + Weighted KNN)
        X_raw, y = self.processor.fit(df)
        
        # 2. Vectorized Feature Engineering
        X_engineered = self.processor.transform_input(X_raw)
        
        # 3. Scale Features
        self.processor.scaler.fit(X_engineered)
        X_scaled = self.processor.scaler.transform(X_engineered)
        
        # 4. Advanced Balancing (SMOTEENN)
        sm = SMOTEENN(random_state=42)
        X_res, y_res = sm.fit_resample(X_scaled, y)
        
        # 5. Top-3 Winning Models from Research
        models = [
            ('xgb', xgb.XGBClassifier(
                n_estimators=150, 
                max_depth=6, 
                learning_rate=0.06, 
                random_state=42, 
                eval_metric='logloss'
            )),
            ('etc', ExtraTreesClassifier(
                n_estimators=100, 
                max_depth=7, 
                random_state=42
            )),
            ('rf', RandomForestClassifier(
                n_estimators=25, 
                max_depth=3, 
                random_state=42
            ))
        ]
        
        self.ensemble = VotingClassifier(estimators=models, voting='soft')
        self.ensemble.fit(X_res, y_res)
        
        # 6. Setup Explainer
        self.explainer = DiabetesExplainer(self.processor.reference_df.mean())
        return self

    def predict(self, features):
        """Inference with Top-3 Ensemble."""
        if self.ensemble is None:
            raise RuntimeError("Model not trained.")
            
        input_df = pd.DataFrame([features])
        X_engineered = self.processor.transform_input(input_df)
        X_scaled = self.processor.scaler.transform(X_engineered)
        
        prob = self.ensemble.predict_proba(X_scaled)[0][1]
        pred = self.ensemble.predict(X_scaled)[0]
        
        factors = self.explainer.get_top_factors(features)
        reason = self.explainer.generate_explanation(pred, prob, factors, features)
        
        return {
            "prediction": int(pred),
            "probability": float(prob),
            "explanation": reason
        }
