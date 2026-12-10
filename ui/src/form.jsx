import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { and, isObjectControl, isStringControl, rankWith, schemaMatches } from "@jsonforms/core";
import { JsonForms, withJsonFormsControlProps } from "@jsonforms/react";
import { vanillaCells, vanillaRenderers } from "@jsonforms/vanilla-renderers";

function LongText({ data, handleChange, path, label, description, enabled, errors }) {
  return (
    <label className="control">
      <span className="label">{label}</span>
      {description ? <span className="description">{description}</span> : null}
      <textarea
        className="input"
        rows={8}
        value={data ?? ""}
        disabled={enabled === false}
        onChange={(event) => handleChange(path, event.target.value)}
      />
      {errors ? <span className="error">{errors}</span> : null}
    </label>
  );
}

const longText = {
  tester: rankWith(10, (uischema, schema) => {
    if (!isStringControl(uischema, schema)) return false;
    return /\/(sql|probe)$/.test(uischema.scope || "");
  }),
  renderer: withJsonFormsControlProps(LongText),
};

function MapEditor({ data, handleChange, path, label, description, enabled }) {
  const entries = Object.entries(data && typeof data === "object" ? data : {});
  const write = (next) => handleChange(path, next);
  return (
    <fieldset className="control">
      <legend className="label">{label}</legend>
      {description ? <span className="description">{description}</span> : null}
      {entries.map(([key, val], index) => (
        <div className="map-row" key={`${index}`}>
          <input
            value={key}
            disabled={enabled === false}
            aria-label="Kept as"
            onChange={(event) => {
              const next = {};
              entries.forEach(([itemKey, itemValue], itemIndex) => {
                next[itemIndex === index ? event.target.value : itemKey] = itemValue;
              });
              write(next);
            }}
          />
          <input
            value={val ?? ""}
            disabled={enabled === false}
            aria-label="From column"
            onChange={(event) => write({ ...data, [key]: event.target.value })}
          />
          <button
            type="button"
            onClick={() => {
              const next = { ...data };
              delete next[key];
              write(next);
            }}
          >Delete</button>
        </div>
      ))}
      <button type="button" onClick={() => write({ ...(data || {}), "": "" })}>Add</button>
    </fieldset>
  );
}

const mapControl = {
  tester: rankWith(20, and(
    isObjectControl,
    schemaMatches((schema) => Boolean(schema.additionalProperties) && !schema.properties),
  )),
  renderer: withJsonFormsControlProps(MapEditor),
};

const renderers = [mapControl, longText, ...vanillaRenderers];

const checkDetail = {
  type: "VerticalLayout",
  elements: [
    { type: "Control", scope: "#/properties/when" },
    { type: "Control", scope: "#/properties/sql" },
    { type: "Control", scope: "#/properties/bind" },
    { type: "Control", scope: "#/properties/missing" },
    { type: "Control", scope: "#/properties/into" },
    { type: "Control", scope: "#/properties/same/properties/left" },
    { type: "Control", scope: "#/properties/same/properties/right" },
    { type: "Control", scope: "#/properties/same/properties/reason" },
  ],
};

const uischema = {
  type: "VerticalLayout",
  elements: [
    { type: "Control", scope: "#/properties/name" },
    { type: "Control", scope: "#/properties/noun" },
    { type: "Control", scope: "#/properties/argument" },
    { type: "Control", scope: "#/properties/vault_role" },
    { type: "Control", scope: "#/properties/tables" },
    { type: "Control", scope: "#/properties/sql", options: { multi: true } },
    { type: "Control", scope: "#/properties/fields" },
    { type: "Control", scope: "#/properties/identify" },
    { type: "Control", scope: "#/properties/decide" },
    {
      type: "Group",
      label: "Record",
      elements: [
        { type: "Control", scope: "#/properties/write/properties/tool" },
        { type: "Control", scope: "#/properties/write/properties/vault_role" },
        { type: "Control", scope: "#/properties/write/properties/table" },
        { type: "Control", scope: "#/properties/write/properties/description" },
        { type: "Control", scope: "#/properties/write/properties/intro" },
        { type: "Control", scope: "#/properties/write/properties/headline" },
        { type: "Control", scope: "#/properties/write/properties/probe" },
        { type: "Control", scope: "#/properties/write/properties/examples" },
        { type: "Control", scope: "#/properties/write/properties/columns" },
        { type: "Control", scope: "#/properties/write/properties/assign/properties/column" },
        { type: "Control", scope: "#/properties/write/properties/assign/properties/lock" },
        { type: "Control", scope: "#/properties/write/properties/assign/properties/sql" },
        { type: "Control", scope: "#/properties/write/properties/checks", options: { detail: checkDetail } },
        { type: "Control", scope: "#/properties/write/properties/insert/properties/sql" },
        { type: "Control", scope: "#/properties/write/properties/insert/properties/bind" },
        { type: "Control", scope: "#/properties/write/properties/insert/properties/duplicate" },
      ],
    },
  ],
};

function Form({ schema, data, onChange }) {
  const [value, setValue] = useState(data || {});
  useEffect(() => { setValue(data || {}); }, [data]);
  return (
    <JsonForms
      schema={schema}
      uischema={uischema}
      data={value}
      renderers={renderers}
      cells={vanillaCells}
      onChange={({ data: next }) => {
        setValue(next);
        onChange(next);
      }}
    />
  );
}

let root = null;

window.SyndicConnectors = {
  mount(element, schema, data, onChange) {
    if (root) root.unmount();
    root = createRoot(element);
    root.render(<Form schema={schema} data={data} onChange={onChange} />);
  },
};
