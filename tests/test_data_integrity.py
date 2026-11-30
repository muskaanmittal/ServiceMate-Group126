from pathlib import Path
import sys
import pandas as pd
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.data_prep.validate_data import validate_baseline, validate_tables, KEYS

@pytest.fixture(scope='module')
def tables():
    return {n:pd.read_csv(ROOT/('data/processed/books.csv' if n=='books' else f'data/synthetic/{n}.csv'),low_memory=False) for n in KEYS}

def test_exported_baseline():
    assert validate_baseline(ROOT)['test_cases']==55

@pytest.mark.parametrize('name,column,value,message',[
    ('inventory','book_id','INVALID_BOOK','foreign key'),
    ('inventory','available_copies',-1,'Invalid inventory counts'),
    ('inventory','total_copies',999999,'Inventory balance mismatch'),
    ('fines','amount_paise',-100,'Invalid fine amount'),
    ('member_preferences','consent_given',False,'Preference without consent'),
])
def test_corruption_detected(tables,name,column,value,message):
    modified=dict(tables); modified[name]=tables[name].copy()
    modified[name].loc[modified[name].index[0],column]=value
    with pytest.raises(ValueError,match=message):
        validate_tables(modified)

def test_duplicate_primary_key(tables):
    modified=dict(tables); modified['members']=pd.concat([tables['members'],tables['members'].iloc[:1]],ignore_index=True)
    with pytest.raises(ValueError,match='invalid primary key'):
        validate_tables(modified)
