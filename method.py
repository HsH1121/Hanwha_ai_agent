place: str

class Member():
    name: str

    def __init__(self, name, age):
        self.name = name
        self.age = age

    def passed_year(self):
        return self.age + 1

cyj = Member(name="최연정", age=30)
hsh = Member("홍성혁", 24)



instance cyj():
    name: str
    age: int

    def __init__(self, name, age):
        self.name = name
        self.age = age

    def passed_year(self):
        return self.age + 1



instance hsh():
    name: str
    age: int

    def __init__(self, name, age):
        self.name = name
        self.age = age

    def passed_year(self):
        return self.age + 1