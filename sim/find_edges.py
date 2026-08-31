import sumolib
net = sumolib.net.readNet("backend/data/guwahati.net.xml")
edges = net.getEdges()
longest = max(edges, key=lambda e: e.getLength())
print("Longest edge (likely bridge):", longest.getID(), "length:", round(longest.getLength(), 1), "m")
xmin, ymin, xmax, ymax = net.getBoundary()
print("Bounding box:", xmin, ymin, xmax, ymax)
def edge_center(e):
    shape = e.getShape()
    mx = sum(p[0] for p in shape) / len(shape)
    my = sum(p[1] for p in shape) / len(shape)
    return mx, my
nw_edge = min(edges, key=lambda e: edge_center(e)[0] + edge_center(e)[1])
se_edge = max(edges, key=lambda e: edge_center(e)[0] + edge_center(e)[1])
print("NW-most edge (origin candidate):", nw_edge.getID())
print("SE-most edge (destination candidate):", se_edge.getID())
