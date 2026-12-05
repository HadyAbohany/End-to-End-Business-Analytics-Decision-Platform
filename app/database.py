from sqlalchemy import URL, create_engine
from .model import ROOT

engine = create_engine(URL.create("postgresql+psycopg2", database="olist_delay",
                                  query={"host": str(ROOT / ".postgres")}))
