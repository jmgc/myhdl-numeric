from myhdl import block, instance, delay, now, Signal

def trigger(event):
    event.next = not event

class queue:
    def __init__(self):
       self.l = []
       self.sync = Signal(0)
       self.item = None
    def put(self,item):
       # non time-consuming method
       self.l.append(item)
       trigger(self.sync)
    def get(self):
       # time-consuming method
       if not self.l:
          yield self.sync
       self.item = self.l.pop(0)


@block
def testbench():

    q = queue()

    @instance
    def Producer():
        yield delay(120)
        for i in range(5):
            print("%s: PUT item %s" % (now(), i))
            q.put(i)
            yield delay(max(5, 45 - 10*i))

    @instance
    def Consumer():
        yield delay(100)
        while 1:
            print("%s: TRY to get item" % now())
            yield q.get()
            print("%s: GOT item %s" % (now(), q.item))
            yield delay(30)

    return Producer, Consumer


def main():
    testbench().run_sim()


if __name__ == '__main__':
    main()
