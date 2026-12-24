using CairoMakie, CSV, DataFrames, XLSX

set_theme!(Theme(
    font = "Times New Roman",          # or "Times New Roman" / "Arial" if installed
    fontsize = 13,
    Axis = (
        spinewidth = 1.2,
        topspinevisible = true,
        rightspinevisible = true,
        xtickalign = 1,            # inward ticks (Origin style)
        ytickalign = 1,
        xticksmirrored = true,     # ticks on top & right axes too
        yticksmirrored = true,
        xminorticksvisible = true,
        yminorticksvisible = true,
        xminortickalign = 1,
        yminortickalign = 1,
        xminorticks = IntervalsBetween(5),
        yminorticks = IntervalsBetween(5),
        xgridstyle = :dash,
        ygridstyle = :dash,
        xgridcolor = (:gray, 0.25),
        ygridcolor = (:gray, 0.25),
    ),
    Legend = (
        framecolor = :black,
        framewidth = 0.8,
        backgroundcolor = :white,
        padding = (8, 8, 6, 6),
    ),
))

# --- Option A: Load from CSV ---
df = CSV.read("data.csv", DataFrame)

# --- Option B: Load from Excel (.xlsx) instead ---
# df = DataFrame(XLSX.readtable("data.xlsx", "Sheet1"))

# Expects columns: level, src, cells, drag_mean, drag_rms, lift_mean, lift_rms
levels    = string.(df.level)
src       = Symbol.(strip.(string.(df.src)))
cells_m   = Float64.(df.cells) ./ 1e6
drag_mean = Float64.(df.drag_mean)
drag_rms  = Float64.(df.drag_rms)
lift_mean = Float64.(df.lift_mean)
lift_rms  = Float64.(df.lift_rms)

live_idx  = findall(==(:live), src)
const_idx = findall(==(:const), src)

fig = Figure(size = (1150, 460), fontsize = 13)
Label(fig[0, 1:2], "Solar Panel LES Mesh Convergence (U = 65 m/s, Tilt = 12°, Yaw = 0°)",
      fontsize = 16, font = :bold)

function plot_panel!(pos, ymean, yrms, title_str, ylabel_str, color)
    ax = Axis(pos;
        title = title_str,
        xlabel = "Mesh Cell Count [Millions]",
        ylabel = ylabel_str,
        xgridcolor = (:gray, 0.2),
        ygridcolor = (:gray, 0.2),
    )

    band!(ax, cells_m, ymean .- yrms, ymean .+ yrms; color = (color, 0.14))
    lines!(ax, cells_m, ymean; color = color, linewidth = 2)

    if !isempty(live_idx)
        errorbars!(ax, cells_m[live_idx], ymean[live_idx], yrms[live_idx]; color = color, whiskerwidth = 7)
        scatter!(ax, cells_m[live_idx], ymean[live_idx]; color = color, marker = :circle, markersize = 10, label = "Current runs (live)")
    end
    if !isempty(const_idx)
        errorbars!(ax, cells_m[const_idx], ymean[const_idx], yrms[const_idx]; color = :gray45, whiskerwidth = 7)
        scatter!(ax, cells_m[const_idx], ymean[const_idx]; color = :gray45, marker = :rect, markersize = 10, label = "Prev ref (const)")
    end

    for i in eachindex(levels)
        text!(ax, cells_m[i], ymean[i] + yrms[i];
            text = "$(levels[i])\n$(round(ymean[i]; digits=1)) N",
            align = (:center, :bottom), offset = (0, 4), fontsize = 10, color = :gray20,
        )
    end

    axislegend(ax; position = :rb, framecolor = (:gray, 0.3), backgroundcolor = (:white, 0.85))
    return ax
end

plot_panel!(fig[1, 1], drag_mean, drag_rms, "Panel Drag (Mean ± RMS)", "Drag Force [N]", :steelblue)
plot_panel!(fig[1, 2], lift_mean, lift_rms, "Panel Lift (Mean ± RMS)", "Lift Force [N]", :darkorange)

display(fig)  # Shows in VS Code Plot Pane
save("graph.png", fig; px_per_unit = 3)
save("graph.pdf", fig)