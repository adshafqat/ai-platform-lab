def response_generator(count,data):
    answer = []
    for i in range(count):
        answer.append(f"{i}: {data}") 
        i = i + 1
    return answer
print(f"{response_generator(5,'Pappo cant dance')}")