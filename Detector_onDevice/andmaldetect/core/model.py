from typing import Optional
import dgl
import dgl.nn.pytorch as graph_nn
import torch
import torch.nn.functional as F
from dgl.nn import Sequential
from torch import nn

class MalwareDetector(nn.Module):
    def __init__(
            self,
            input_dimension: int,
            convolution_algorithm: str,
            convolution_count: int,
    ):
        super().__init__()
        supported_algorithms = ['GraphConv', 'SAGEConv', 'TAGConv', 'DotGatConv']
        if convolution_algorithm not in supported_algorithms:
            raise ValueError(
                f"{convolution_algorithm} is not supported. Supported algorithms are {supported_algorithms}")
        self.convolution_layers = []
        convolution_dimensions = [64, 32, 16]
        for dimension in convolution_dimensions[:convolution_count]:
            self.convolution_layers.append(self._get_convolution_layer(
                name=convolution_algorithm,
                input_dimension=input_dimension,
                output_dimension=dimension
            ))
            input_dimension = dimension
        self.convolution_layers = Sequential(*self.convolution_layers)
        self.last_dimension = input_dimension
        self.classify = nn.Linear(input_dimension, 1)
        # Metrics
        self.loss_func = nn.BCEWithLogitsLoss()

    @staticmethod
    def _get_convolution_layer(
            name: str,
            input_dimension: int,
            output_dimension: int
    ) -> Optional[nn.Module]:
        return {
            "GraphConv": graph_nn.GraphConv(
                input_dimension,
                output_dimension,
                activation=F.relu
            ),
            "SAGEConv": graph_nn.SAGEConv(
                input_dimension,
                output_dimension,
                activation=F.relu,
                aggregator_type='mean',
                norm=F.normalize
            ),
            "DotGatConv": graph_nn.DotGatConv(
                input_dimension,
                output_dimension,
                num_heads=1
            ),
            "TAGConv": graph_nn.TAGConv(
                input_dimension,
                output_dimension,
                k=4
            )
        }.get(name, None)

    def forward(self, g: dgl.DGLGraph) -> torch.Tensor:
        with g.local_scope():
            h = g.ndata['features']
            h = self.convolution_layers(g, h)
            g.ndata['h'] = h if len(self.convolution_layers) > 0 else h[0]
            # Calculate graph representation by averaging all the node representations.
            hg = dgl.mean_nodes(g, 'h')
            return self.classify(hg).squeeze()

    def configure_optimizers(self) -> torch.optim.Adam:
        optimizer = torch.optim.Adam(self.parameters(), lr=1e-3)
        return optimizer
