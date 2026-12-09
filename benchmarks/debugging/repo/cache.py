class Cache:
    def __init__(self): self.values={}
    def get(self,key,default=None): return self.values.get(key) or default
    def put(self,key,value): self.values[key]=value
