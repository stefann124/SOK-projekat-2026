# Nazivi `entry_points` grupa preko kojih se plugini registruju i otkrivaju.
#
# Grupa je proizvoljan string i nema veze sa imenima Python paketa — plugin se za grupu
# prijavljuje u svom `pyproject.toml`:
#
#     [project.entry-points."graph_explorer.datasource"]
#     json = "graph_explorer.datasource.json.datasource:JsonDataSource"
#
# Dve grupe postoje da bi platforma mogla da razlikuje vrstu plugina bez učitavanja klase.

DATASOURCE_GROUP = "graph_explorer.datasource"
VISUALIZER_GROUP = "graph_explorer.visualizer"
