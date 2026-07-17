"use client";

import { Line } from "@ant-design/charts";

interface PriceChartProps {
  predictDate: string;
  prices: number[];
  pBase: number;
}

export default function PriceChart({ predictDate, prices, pBase }: PriceChartProps) {
  const data = prices.map((price, i) => {
    const totalMinutes = i * 15;
    const hour = Math.floor(totalMinutes / 60);
    const minute = totalMinutes % 60;
    return {
      time: `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`,
      price,
    };
  });

  const priceMax = Math.max(...prices);
  const yDomainMax = Math.ceil(priceMax / 50) * 50;

  const config = {
    data,
    xField: "time",
    yField: "price",
    shapeField: "smooth",
    height: 320,
    scale: {
      y: {
        domain: [0, yDomainMax],
      },
    },
    axis: {
      x: {
        title: "时段",
        labelAutoRotate: true,
        tickInterval: 8,
      },
      y: {
        title: "电价 (元/MWh)",
      },
    },
    style: {
      stroke: "#5B8DEF",
      lineWidth: 2,
    },
    annotations: pBase
      ? [
          {
            type: "lineY",
            yField: pBase,
            style: { stroke: "#d97479", lineDash: [4, 4] },
            label: {
              text: `基准价 ${pBase}`,
              position: "right",
              style: { fill: "#d97479", fontSize: 11 },
            },
          },
        ]
      : [],
    title: {
      text: `${predictDate} 电价预测曲线`,
      style: { fontSize: 14 },
    },
  };

  return (
    <div style={{ padding: "8px 0" }}>
      <Line key={predictDate} {...config} />
    </div>
  );
}
