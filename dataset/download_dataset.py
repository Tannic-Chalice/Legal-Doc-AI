# dataset/download_data.py
from datasets import load_dataset
import pandas as pd

print("Downloading ILDC dataset...")
ds = load_dataset("rceborg/ildc", split="train", trust_remote_code=True)
df = ds.to_pandas()
df.to_csv("dataset/ildc_train.csv", index=False)
print(f"Saved {len(df)} rows to dataset/ildc_train.csv")